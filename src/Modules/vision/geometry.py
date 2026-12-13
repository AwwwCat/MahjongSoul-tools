"""Image-evidence splits and variable-width river placement, before classification."""
import cv2
import numpy as np

from .config import VISION_CONFIG
from .templates import face_surface_mask


def valid_scene_image(image):
    """Scene and button coordinates are calibrated for 16:9 BGR frames."""
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
            or image.ndim != 3 or image.shape[2] != 3):
        return False
    height, width = image.shape[:2]
    if min(height, width) < 64:
        return False
    ref_width, ref_height = VISION_CONFIG["reference_size"]
    ratio = width / height
    return (abs(ratio / (16 / 9) - 1) <= .015
            and abs(ratio / (ref_width / ref_height) - 1) <= VISION_CONFIG["aspect_tolerance"])


def row_boundary_visible(image, box, boundary):
    """Require a real horizontal tile edge near a predicted row boundary."""
    x, y, width, height = map(int, box)
    inset = max(1, round(width*.08))
    patch = image[max(y, boundary-3):min(y+height, boundary+4), x+inset:x+width-inset]
    if patch.shape[0] < 2 or patch.shape[1] < 8:
        return False
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
    edges = (np.abs(np.diff(gray, axis=0)) > 16).mean(axis=1)
    return bool(np.any(edges >= .6))


def grid_edges_visible(image, box, grid):
    """Prove both row and occupied column seams before splitting a wide blob."""
    x, y, width, height = map(int, box)
    columns = round(width/np.linalg.norm(grid['basis'][0]))
    rows = round(height/np.linalg.norm(grid['basis'][1]))
    if columns < 2 or rows < 2 or columns > grid['columns'] or rows > grid['rows']:
        return False
    if any(not row_boundary_visible(image, box, round(y+row*height/rows))
           for row in range(1, rows)):
        return False
    transposed = np.transpose(image, (1, 0, 2))
    seams = 0
    for row in range(rows):
        top, bottom = round(y+row*height/rows), round(y+(row+1)*height/rows)
        occupied = []
        for column in range(columns):
            left, right = round(x+column*width/columns), round(x+(column+1)*width/columns)
            patch = image[top:bottom, left:right]
            occupied.append(bool(patch.size) and float(face_surface_mask(patch).mean()) >= .5)
        for column in range(1, columns):
            if occupied[column-1] and occupied[column]:
                boundary = round(x+column*width/columns)
                if not row_boundary_visible(transposed, (top, x, bottom-top, width), boundary):
                    return False
                seams += 1
    return seams > 0


def split_touching(image, box, nominal, depth=0):
    x,y,width,height=map(int,box)
    normal_width,normal_height=nominal
    if depth>=4 or width<1.6*normal_width or height<.8*normal_height or height>1.5*normal_height:
        return [tuple(box)]
    patch=image[y:y+height,x:x+width]
    if patch.shape[:2]!=(height,width):return [tuple(box)]
    gray=cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY).astype(np.float32)
    middle=gray[round(height*.15):round(height*.85)]
    if middle.shape[0]<6:return [tuple(box)]
    edges=(np.abs(np.diff(middle,axis=1))>16).mean(axis=0)
    minimum=max(8,round(normal_width*.55))
    positions=[i for i in range(minimum,width-minimum+1) if edges[i-1]>=.6]
    if not positions:return [tuple(box)]
    cut=max(positions,key=lambda i:edges[i-1]-.001*abs(i-width/2))
    return (split_touching(image,(x,y,cut,height),nominal,depth+1)+
            split_touching(image,(x+cut,y,width-cut,height),nominal,depth+1))


def variable_river(boxes, grid, image, diagnostics=None, recover_missing=True):
    """Return None for ordinary grids, otherwise parse six physical tiles per row."""
    basis=np.column_stack(grid['basis']).astype(float)
    try:inverse=np.linalg.inv(basis)
    except np.linalg.LinAlgError:return None
    pitch=float(np.linalg.norm(basis[:,0]))
    typical=[b['bbox'] for b in boxes if .5*pitch<=b['bbox'][2]<=1.18*pitch]
    if not typical:return None
    normal_width=float(np.median([b[2] for b in typical]))
    normal_height=float(np.median([b[3] for b in typical]))
    def sideways(box):
        w,h=box[2:4]
        # On a deep top river, distant rows lower the median upright height.
        return w>1.22*normal_width and (h<.95*normal_height or (w>=1.35*h and h<=1.1*normal_height))
    if not any(sideways(b['bbox']) for b in boxes):return None
    origin=np.asarray(grid['origin'],float)
    direction=basis[:,0]/pitch
    rows={}
    for tile in boxes:
        x,y,w,h=tile['bbox']
        coordinate=inverse@(np.array([x+w/2,y+h/2])-origin)
        if 'slot' in tile:
            row, column = tile['slot']
            rows.setdefault(row, []).append((column, tile))
            continue
        row=int(round(coordinate[1]))
        if 0<=row<grid['rows'] and abs(coordinate[1]-row)<=.48:
            rows.setdefault(row,[]).append((float(coordinate[0]),tile))
    result=[]
    for row in range(grid['rows']):
        pending=[tile for _,tile in sorted(rows.get(row,[]),key=lambda item:item[0])]
        if not pending:
            if any(r>row for r in rows) and diagnostics is not None:diagnostics['incomplete']=True
            break
        extra=0.
        count=0
        for column in range(grid['columns']):
            center=origin+basis@np.array([column,row])+direction*extra
            # A new riichi must not reassign already confirmed slots in older rows.
            chosen = next((t for t in pending if t.get('slot') == (row, column)), None)
            if chosen is None:
                for tile in pending:
                    if 'slot' in tile:
                        continue
                    x, y, w, h = tile['bbox']
                    actual = np.array([x+w/2, y+h/2])
                    # Perspective also widens upright tiles near the edge of the table.
                    expected = center + direction*(w-normal_width)/2 if sideways(tile['bbox']) else center
                    if abs(float((actual-expected)@direction)) <= grid['tolerance']:
                        chosen = tile
                        break
            if chosen is None:
                if not recover_missing:break
                # A missing detection is recoverable only with actual pale surface.
                x,y=round(center[0]-normal_width/2),round(center[1]-normal_height/2)
                w,h=round(normal_width),round(normal_height)
                if x<0 or y<0 or x+w>image.shape[1] or y+h>image.shape[0]:break
                fill=float(face_surface_mask(image[y:y+h,x:x+w]).mean())
                if fill<.5:break
                chosen={'bbox':[x,y,w,h],'shape_score':fill,'recovered_from_grid':True}
            else:
                pending.remove(chosen)
            chosen={**chosen,'slot':(row,column),'sideways':sideways(chosen['bbox'])}
            result.append(chosen)
            count+=1
            if chosen['sideways']:extra+=chosen['bbox'][2]-normal_width
            if not pending:break
        if pending or (count<grid['columns'] and any(r>row for r in rows)):
            if diagnostics is not None:diagnostics['incomplete']=True
            break
        if count<grid['columns']:break
    return result
