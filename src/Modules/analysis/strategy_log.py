"""Readable strategy events shared by the GUI and capture tools."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sys
from threading import Lock

from .yakuman.evaluator import TARGET_FAMILIES, _label_to_tile, _target_distance, _target_score
from .yakuman.models import YAKUMAN_NAMES, tile_display
from .yakuman.config import PROJECT_ROOT


LOG_ROOT = PROJECT_ROOT/"logs/strategy"
LOG_TIMEZONE = timezone(timedelta(hours=8))
GOALS = {
    "kokushi_musou": "保留十三种幺九字牌，并凑出一组对子；不能吃碰。",
    "kokushi_musou_13_wait": "保持闭门，收集十三种各一张的幺九字牌，追求十三面听。",
    "suuankou": "保持闭门，凑四组暗刻和一组对子；暗杠可以保留。",
    "suuankou_tanki": "保持闭门，先凑四组暗刻，再单骑等雀头。",
    "daisangen": "把白、发、中各凑成一组刻子，再完成其余面子和雀头。",
    "shousuushii": "东南西北中三种做刻子，另一种做对子，再完成剩余面子。",
    "daisuushii": "东南西北全部做刻子，再凑一组雀头。",
    "tsuuiisou": "最终只保留字牌，凑成完整和牌结构。",
    "chinroutou": "最终只保留万筒索的一、九，凑成刻子和雀头。",
    "ryuuiisou": "最终只使用二三四六八索和发，凑成完整和牌结构。",
    "chuuren_poutou": "保持闭门，在同一花色中凑出1112345678999，再加任意同色牌。",
    "junsei_chuuren_poutou": "保持闭门，先凑同色1112345678999，追求九面听。",
    "suukantsu": "完成四组已经声明的杠，并凑出雀头。",
}
CHOICES = {"pon": "碰", "chi": "吃", "kan": "杠", "win": "和牌", "cancel": "跳过"}


def _tile_text(value):
    try:
        number = _label_to_tile(value) if isinstance(value, str) else value
        if isinstance(number, bool) or not isinstance(number, int):
            return "未知"
        text = tile_display(number)
        return "赤"+text if isinstance(value, str) and value.startswith("0") else text
    except (ValueError, TypeError):
        return "未知"


def _tiles_text(tiles):
    return " ".join("未知" if not isinstance(tile, dict) else "牌背" if tile.get("is_back") else _tile_text(tile.get("label"))
                    for tile in tiles) or "无"


class StrategyLog:
    log_name = "策略"
    directory = LOG_ROOT
    prefix = "strategy"
    step_name = "步"

    def __init__(self, path=None, *, console=True, warning=None):
        stamp = datetime.now(LOG_TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
        self.path = Path(path) if path is not None else self.directory/f"{self.prefix}-{stamp}-{os.getpid()}.log"
        self.console = console
        self._warning = warning
        self._lock = Lock()
        self._started = False
        self._file_failed = False
        self._console_failed = False
        self._step = 0
        self._last_decision = None
        self._target = None
        self._settlement = None

    def _console(self, message):
        if not self.console or self._console_failed or sys.stdout is None:
            return
        try:
            # VS Code's Output panel/pipes expect UTF-8 even when Windows'
            # redirected Python stdout defaults to the system code page.
            binary = getattr(sys.stdout, "buffer", None)
            if binary is not None and not sys.stdout.isatty():
                sys.stdout.flush()
                binary.write((message+"\n").encode("utf-8"))
                binary.flush()
                return
            try:
                print(message, flush=True)
            except UnicodeEncodeError:
                encoding = getattr(sys.stdout, "encoding", None) or "ascii"
                print(message.encode(encoding, errors="backslashreplace").decode(encoding), flush=True)
        except (OSError, ValueError) as error:
            self._console_failed = True
            if self._warning is not None:
                self._warning(f"{self.log_name}终端输出不可用：{error}；文件日志继续保留。")

    def _file_error(self, error):
        self._file_failed = True
        message = f"{self.log_name}日志无法写入：{error}；本次继续使用终端输出。"
        self._console(message)
        if self._warning is not None:
            self._warning(message)

    def _header(self):
        return ("雀魂策略逐步记录（UTC+08:00）\n手牌与进度基于当前识别；路线评分是估算，不是准确和牌率。\n"
                "多路线模式先比较各役满核心收益之和，同族变体不重复累加；主要显示目标不限制其他路线参与切牌。\n"
                "核心已成形时再提高完整和牌结构的权重；focused 对照模式保留旧单目标排序。\n"
                "完全同分时按固定牌号顺序选择；进张列表来自当前代表性计划，不代表所有可行方案。\n"
                "只记录新建议、实际发送动作和结算，不记录每一帧；已发送点击不等于游戏已确认成功。\n\n")

    def _start(self):
        if self._started:
            return
        self._started = True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("x", encoding="utf-8") as output:
                output.write(self._header())
        except OSError as error:
            self._file_error(error)
        else:
            self._console(f"[{self.log_name}日志] 完整中文记录：{self.path}")

    def _write(self, heading, lines, *, new_step=True):
        self._start()
        if new_step:
            self._step += 1
        now = datetime.now(LOG_TIMEZONE).strftime("%H:%M:%S")
        title = f"[{now}] 第 {self._step:03d} {self.step_name} | {heading}"
        self._console(title)
        if not self._file_failed:
            try:
                with self.path.open("a", encoding="utf-8") as output:
                    output.write(title+"\n"+"\n".join(lines)+"\n\n")
            except OSError as error:
                self._file_error(error)

    def _hand(self, regions):
        return [f"手牌：{_tiles_text(regions.get('hand', {}).get('tiles', []))}",
                f"摸牌：{_tiles_text(regions.get('draw', {}).get('tiles', []))}",
                f"自家副露：{_tiles_text(regions.get('meld_self', {}).get('tiles', []))}"]

    def record(self, update, *, state=None):
        with self._lock:
            self._record(update, state or {})

    def _record(self, update, state):
        self._start()
        analysis = update.analysis_result
        control = update.control_result
        raw_action = getattr(control, "action", None)
        action = raw_action if isinstance(raw_action, dict) else {}
        performed = getattr(control, "performed", False)
        status = getattr(control, "status", "")
        regions = getattr(update.vision_result, "regions", {})
        if not isinstance(regions, dict):
            regions = {}
        if action.get("type") == "settlement":
            stage = action.get("stage")
            if stage != self._settlement or performed:
                name = "小局结算" if stage == "hand" else "终局"
                previous = YAKUMAN_NAMES.get(self._target, "尚未确认")
                self._write(f"{name} | {status}", [f"本局最后目标：{previous}", f"状态：{status}"])
            self._settlement = stage
            self._last_decision = self._target = None
            return
        self._settlement = None
        own_tiles = [tile for name in ("hand", "draw") for tile in regions.get(name, {}).get("tiles", [])]
        if (own_tiles and len(own_tiles) % 3 == 1 and not regions.get("draw", {}).get("tiles")
                and all(isinstance(tile, dict) and tile.get("label") is not None for tile in own_tiles)
                and all(regions.get(name, {}).get("complete") is True for name in ("hand", "draw", "meld_self"))):
            self._last_decision = None
        recommendation = getattr(analysis, "recommendation", None)
        logged_decision = False
        if recommendation is not None and getattr(analysis, "decision_updated", False):
            key = (tuple((name, tuple((tile.get("label"), bool(tile.get("is_back"))) for tile in regions.get(name, {}).get("tiles", [])))
                         for name in ("hand", "draw", "meld_self")), recommendation.target_id, recommendation.discard_tile)
            if key != self._last_decision:
                self._decision(recommendation, regions, control, state)
                self._last_decision = key
                logged_decision = True
        if performed and action.get("type") == "discard" and not logged_decision:
            target = YAKUMAN_NAMES.get(self._target, "普通效率")
            self._write(f"执行追{target}的建议：切 {_tile_text(action.get('label'))}（点击已发送，待画面确认）",
                        [f"执行状态：{status}"], new_step=False)
        elif performed and action.get("type") == "call":
            name = CHOICES.get(action.get("choice"), "未知鸣牌")
            target = YAKUMAN_NAMES.get(state.get("target_id") or self._target, "尚未确认")
            lines = self._hand(regions)+[f"当前已确认目标：{target}",
                    f"当前来牌：{_tile_text(action.get('offered_tile'))}", f"本次理由：{status}"]
            for item in action.get("evaluations", ()):
                lines.append(f"{CHOICES.get(item['kind'], item['kind'])}的评估：{'接受' if item['accepted'] else '拒绝'}；{item['reason']}")
            lines.append("动作：点击已发送，等待后续画面确认；此处不代表吃碰杠或和牌成功。")
            self._write(f"追{target} | {name} | {status}", lines)

    def _decision(self, recommendation, regions, control, state):
        multi = recommendation.selection_mode == "multi_route"
        target = recommendation.target_id
        if target is None and recommendation.discard_tile is None:
            target = state.get("target_id") or self._target
        name = YAKUMAN_NAMES.get(target, "普通效率")
        lines = self._hand(regions)
        if target != self._target:
            old = YAKUMAN_NAMES.get(self._target)
            lines.append(f"目标变化：{old} -> {name}" if old else f"本局选定目标：{name}")
        self._target = target
        lines.extend([f"目标怎么做：{GOALS.get(target, '没有选定役满路线，按普通向听选择。')}",
                      f"为什么这样切：{recommendation.reason}"])
        if multi:
            lines.append("当前为多路线综合取舍；以上目标仅为主要机会显示，不是唯一追求方向。")
        if state.get("target_id") is not None:
            lines.append(f"目标已保持 {state['target_turns']} 个自己回合；最低保持 {state['min_hold_turns']} 回合。")
            candidate = state.get("candidate_id")
            if candidate is not None:
                lines.append(f"换线候选：{YAKUMAN_NAMES.get(candidate, candidate)}，连续更优 {state['candidate_turns']}/{state['confirm_turns']} 个自己回合。")
        selected = recommendation.selected
        if multi and selected is not None:
            from .yakuman.evaluator import _route_score, _structural_score
            families = {}
            for item in selected.targets:
                family = TARGET_FAMILIES.get(item.target_id, item.target_id)
                value = item.route_value if item.route_value is not None else item.pursuit_probability
                if family not in families or value > families[family][0]:
                    families[family] = (value, item)
            lines.append(f"综合核心收益：{selected.total_score:.6g}（启发式评分，不是和牌率）。")
            lines.append("各路线核心条件（同族取最高贡献）：")
            for value, item in sorted(families.values(), key=lambda pair: -pair[0]):
                if item.draws_needed >= 99:
                    lines.append(f"  {item.name}：当前结构不适用。")
                else:
                    lines.append(f"  {item.name}：{item.core_details or '按该役满结构估算'}；核心差{item.core_draws_needed}张，"
                                 f"贡献{value:.6g}；完整成牌仍差{item.draws_needed}张。")
            comparisons = [f"切{_tile_text(option.discard_tile)}：综合{_route_score(option.targets):.6g}，"
                           f"结构潜力{_structural_score(option.targets):.6g}，普通向听{option.normal_shanten}"
                           for option in recommendation.options[:3]]
            lines.append("切牌比较（综合所有路线，实际前三项）："+"；".join(comparisons))
        if not multi and selected is not None and target is not None:
            family = TARGET_FAMILIES.get(target, target)
            estimates = [item for item in selected.targets if TARGET_FAMILIES.get(item.target_id, item.target_id) == family]
            best = max(estimates, key=lambda item: item.pursuit_probability, default=None)
            if best is not None:
                distance = _target_distance(selected.targets, target)
                lines.append(f"当前方案还需补 {distance} 张；加权路线评分 {_target_score(selected.targets, target):.5g}。")
                lines.append("当前代表性方案的自摸进张："+(" ".join(map(_tile_text, best.draw_acceptance_tiles)) or "无"))
                lines.append("可碰进张："+(" ".join(map(_tile_text, best.pon_acceptance_tiles)) or "无")+
                             "；可吃进张："+(" ".join(map(_tile_text, best.chi_acceptance_tiles)) or "无"))
                suits = {tile//9 for tile in best.acceptance_tiles if tile < 27}
                if family == "chuuren_poutou" and len(suits) == 1:
                    lines.append(f"当前九莲代表方案花色：{('万子', '筒子', '索子')[next(iter(suits))]}。")
            counts = Counter()
            for region in ("hand", "draw"):
                for tile in regions.get(region, {}).get("tiles", []):
                    try:
                        counts[_label_to_tile(tile.get("label"))] += 1
                    except ValueError:
                        continue
            comparisons = []
            for option in recommendation.options[:3]:
                comparisons.append(f"切{_tile_text(option.discard_tile)}：差{_target_distance(option.targets, target)}张，"
                                   f"评分{_target_score(option.targets, target):.5g}，普通向听{option.normal_shanten}，"
                                   f"{'拆暗刻' if counts[option.discard_tile] == 3 else '不拆暗刻'}")
            lines.append("切牌比较（同一目标，按实际排序列前三项）："+"；".join(comparisons))
        action = getattr(control, "action", None)
        sent = getattr(control, "performed", False) and isinstance(action, dict) and action.get("type") == "discard"
        lines.append("执行：点击已发送，待画面确认。" if sent else f"执行：仅生成建议；{getattr(control, 'status', '') or '尚未发送点击'}")
        choice = f"建议切 {_tile_text(recommendation.discard_tile)}" if recommendation.discard_tile is not None else "等待游戏和牌提示"
        if recommendation.discard_tile is not None:
            choice += "（点击已发送，待确认）" if sent else "（仅建议）"
        goal = f"追{name}" if target is not None else "普通效率"
        if multi and target is not None:
            goal = f"多路线分析（主要机会：{name}）"
        self._write(f"{goal} | {choice} | {recommendation.reason}", lines)

    def error(self, message):
        with self._lock:
            self._write(f"处理暂停 | {message}", [str(message)], new_step=False)
