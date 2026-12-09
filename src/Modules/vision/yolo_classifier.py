"""Mahjong YOLO classification on tile crops, with explicit unknown rejection."""
import cv2
import numpy as np
from PIL import Image

from .onnx_model import OnnxTileModel
from .templates import REQUIRED_LABELS


class YoloOnnxModel(OnnxTileModel):
    def __init__(self,directory,device='auto'):
        super().__init__(directory,device)
        if set(self.labels)!=set(range(38)) or set(self.labels.values())!=set(REQUIRED_LABELS)|{'unknown'}:
            raise ValueError('YOLO 模型必须包含 37 牌类和 unknown，类别索引须连续。')
        if not self.preprocessing.get('output_probabilities'):
            raise ValueError('YOLO 导出必须明确输出概率，不得重复 softmax。')

    def preprocess(self,images):
        size=self.preprocessing['size']
        width,height=size['width'],size['height']
        if width!=224 or height!=224:raise ValueError('该模型要求 224 方形输入。')
        result=[]
        for rgb in images:
            image=Image.fromarray(rgb).convert('RGB')
            ratio=width/max(image.size)
            image=image.resize((max(1,round(image.width*ratio)),max(1,round(image.height*ratio))),Image.Resampling.BILINEAR)
            canvas=Image.new('RGB',(width,height),tuple(self.preprocessing['padding_rgb']))
            canvas.paste(image,((width-image.width)//2,(height-image.height)//2))
            result.append(np.asarray(canvas,dtype=np.float32).transpose(2,0,1)/255.)
        return np.ascontiguousarray(result,dtype=np.float32)


class YoloTileClassifier:
    def __init__(self,directory,device='auto',threshold=.8,batch_size=16):
        if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not 0<threshold<=1 or isinstance(batch_size,bool) or not isinstance(batch_size,int) or batch_size<1:
            raise ValueError('YOLO 阈值或批大小无效。')
        self.model=YoloOnnxModel(directory,device)
        self.threshold=threshold
        self.batch_size=batch_size

    @property
    def status(self):
        return {'name':'yolo26n-cls','runtime':'onnxruntime','device':self.model.device,
                'confidence_threshold':self.threshold,'device_fallback':self.model.fallback_reason}

    def classify_many(self,faces,rotations_by_face,**kwargs):
        if len(faces)!=len(rotations_by_face):raise ValueError('牌面数量与旋转列表不一致。')
        if not faces:return []
        requests=[]
        for index,(face,angles) in enumerate(zip(faces,rotations_by_face)):
            if not angles or not isinstance(face,np.ndarray) or face.dtype!=np.uint8 or face.ndim!=3 or face.shape[2]!=3 or not face.size:
                raise ValueError('必须提供非空 BGR uint8 牌面及旋转角度。')
            for angle in angles:
                if angle not in (0,90,180,270):raise ValueError('旋转角度必须是 0/90/180/270。')
                rotated=np.ascontiguousarray(np.rot90(face,angle//90))
                requests.append((index,angle,cv2.cvtColor(rotated,cv2.COLOR_BGR2RGB)))
        maxima=[None]*len(faces)
        for start in range(0,len(requests),self.batch_size):
            batch=requests[start:start+self.batch_size]
            rows=self.model.predict([row[2] for row in batch])
            if rows.shape!=(len(batch),38) or not np.isfinite(rows).all() or (rows<0).any() or not np.allclose(rows.sum(1),1,atol=.005):
                raise ValueError('YOLO 返回的概率矩阵不合法。')
            for (index,angle,_),scores in zip(batch,rows):
                if maxima[index] is None or float(scores.max())>float(maxima[index][0].max()):
                    maxima[index]=(scores,angle)
        results=[]
        for scores,angle in maxima:
            order=np.argsort(scores)[::-1]
            label=self.model.labels[int(order[0])]
            score=float(scores[order[0]])
            reason='unknown_tile' if label=='unknown' else 'low_yolo_confidence' if score<self.threshold else None
            results.append({'label':label if reason is None else None,'candidate':label,'score':score,
                            'margin':score-float(scores[order[1]]),'orientation':angle,'reason':reason})
        return results
