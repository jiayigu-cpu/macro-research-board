# -*- coding: utf-8 -*-
"""已修 bug 的登记表：一条 bug 一行，属性测试从这张表取标题与判据。

约束：表里每条 bug 必须有至少一条属性测试（tests/test_meta.py 强制校验）；
反过来，属性测试也只能引用表里存在的编号，防止「顺手写个测试也算覆盖」。
"""

BUGS = {
    # ---------------- 时间轴与方向判定 ----------------
    "P01": {
        "title": "前值结转产生尾部伪观测，拉平均线导致库存整块消失",
        "symptom": "库存周期显示「不可判」，卦限从 6 误跳 4",
        "cause": "align_monthly 把月份轴推到 PMI 已发布的月份，工业增加值/PPI 复制上期值参与 "
                 "MA3 比较，差值 0.033 落进 0.05 死区",
        "fix": "c90f467：新增 real_tail / tail_idx，方向判定锚定各序列共同真实发布末月",
        "invariant": "判定锚点所在月份，每条序列都必须有真实观测；在尾部追加结转月份不改变判定",
        "files": "macro_v2.py",
    },
    "P02": {
        "title": "均线比较对象错成「3 期前」，拐点被钝化",
        "symptom": "拐点已出现两个月，轴仍显示原方向",
        "cause": "direction() 用 span=3 比较，等于跟半年前的均线比",
        "fix": "7818ac3：均线比较改为「对比上期均线」（span=1）",
        "invariant": "span=1 时方向必须等于本期 MA3 与上期 MA3 之差的符号；单调序列永不判「走平」",
        "files": "macro_v2.py",
    },
    # ---------------- 增长轴 ----------------
    "P03": {
        "title": "增长轴旧规则只看均线方向 + PMI 布尔，连续收缩不扣分",
        "symptom": "PMI 49.3/49.4 连续收缩、螺纹钢走弱、工业增加值环比回落，结论仍是「增长上行」",
        "cause": "旧规则 `g = 1 if (均线上行 or PMI 连续两月>50) else 0`，任一票为真即上行，"
                 "PMI 低于荣枯线完全不扣分",
        "fix": "7818ac3：三票多数决（IAV MA3 环比 / PMI 连续两月同侧 / 螺纹钢对 60 日线）",
        "invariant": "多数决单调性：两票为负且无更多正票时结论不得为上行；全票为负必下行；"
                     "单票永不足以定方向",
        "files": "macro_v2.py",
    },
    "P04": {
        "title": "三票多数决之后又叠加稳定机制，结论与票型自相矛盾",
        "symptom": "三票 1:2 判下行，增长轴仍显示上行；三票打平时又沿用上月方向",
        "cause": "apply_stability 把 flat 解释成「维持原状态」，而三票打平也返回 flat："
                 "一是普通穿越要等第二期，二是打平的那一期会继承上月方向",
        "fix": "01ed025 起增长轴只认多数决结果，不再套稳定机制（缓冲与确认本来就在三票内部）",
        "invariant": "增长轴方向恒等于三票多数决结果，任何外层都不得把 flat 重新解释为「维持」",
        "files": "macro_v2.py",
    },
    "P05": {
        "title": "中性带内缺方向位，卦限流动性位恒为「紧」",
        "symptom": "DR007 明明低于 OMO，卦限仍把流动性记成紧",
        "cause": "price_state_at 返回 neutral，映射表只认 loose/tight，neutral 落到 flat 记 0",
        "fix": "01ed025：中性带内按偏离符号给 tilt",
        "invariant": "tilt 的符号必须与偏离 spread 一致",
        "files": "macro_v2.py",
    },
    # ---------------- 指标字典 ----------------
    "P06": {
        "title": "同一指标两处方向描述互相打脸",
        "symptom": "增长卡写「环比回落」，增长轴写「动能改善」",
        "cause": "卡片按最新一期环比、轴按 MA3 环比，两处各自计算同一件事",
        "fix": "01ed025：read_cn 由 ma3_change 统一生成，前端优先取该字段",
        "invariant": "read_cn 的趋势词与 direction 一一对应，且不含反向词",
        "files": "macro_v2.py, public/app.js",
    },
    "P07": {
        "title": "非百分比指标被标成 pp",
        "symptom": "外汇储备「较上月 +12.00pp」",
        "cause": "read_cn 硬编码 pp 后缀",
        "fix": "01ed025：按 unit 与指标类型决定后缀",
        "invariant": "unit 不是 % 且不是 PMI 时，read_cn 不得出现 pp",
        "files": "macro_v2.py",
    },
    "P08": {
        "title": "利率与规模类指标被硬套「水平为正」",
        "symptom": "DR007 显示「水平为正」，成交额也是",
        "cause": "read_cn 对所有指标都用 level 文案，水平没有正负语义的指标也被套上",
        "fix": "01ed025：LEVEL_IDS 白名单，其余留空",
        "invariant": "不在白名单且没有 MA3 变化时，read_cn 必须为空串",
        "files": "macro_v2.py",
    },
    "P09": {
        "title": "两套贷款口径共用一个中文名",
        "symptom": "投票用累计同比、页面展示 TTM 同比，同一个「贷款同比」出现两个数",
        "cause": "credit_cum_yoy 与 loan_ttm_yoy 同名同 ID",
        "fix": "01ed025：拆成两个 indicator_id，投票口径只认 loan_ttm_yoy",
        "invariant": "indicator_id 与中文名一对一，不允许两个 ID 同名",
        "files": "macro_v2.py",
    },
    # ---------------- 流动性 ----------------
    "P10": {
        "title": "流动性的价与量被合并平均，相反信号互相抵消",
        "symptom": "价松量紧被抹成「中性」",
        "cause": "旧逻辑把资金价格与信用数量加权成一个分数",
        "fix": "01ed025：拆成两段，允许相反，不平均不抵消",
        "invariant": "九种组合标签两两不同；任一腿缺数据即不可判；价松量紧不得声称宽松已传导",
        "files": "macro_v2.py",
    },
    "P11": {
        "title": "社融口径滞后八个月，发布闸门没有提示",
        "symptom": "信用数量数据停在半年前，页面照常给「正常发布」",
        "cause": "quantity_leg 已标 stale，但 build_release 没读这个字段",
        "fix": "01ed025：stale 写入发布闸门原因",
        "invariant": "stale=True 时发布闸门必须含「滞后」原因；滞后超过 3 个月才算 stale",
        "files": "macro_v2.py",
    },
    # ---------------- 政策 ----------------
    "P12": {
        "title": "政策强度把缺失成分的权重重分给其他成分",
        "symptom": "只有社融可用时，指数仍以满权重发布，看不出来缺了 60%",
        "cause": "权重除以可用权重之和，缺口被悄悄摊平",
        "fix": "01ed025：不重新归一，代理+缺失占比超过 50% 停止发布",
        "invariant": "每个成分权重恒等于设计权重；非直接占比 = 代理 + 缺失；超过 0.5 必须 stopped",
        "files": "macro_v2.py",
    },
    "P13": {
        "title": "历史曲线除以可用权重，把缺口摊到其他成分上",
        "symptom": "历史政策曲线的水平随成分缺失情况漂移，与当期口径不一致",
        "cause": "policy_history 里 `num / den`",
        "fix": "01ed025：去掉除法，只用原始权重加权",
        "invariant": "输出值等于按设计权重加权的独立复算值",
        "files": "macro_v2.py",
    },
    # ---------------- 资产裁决 ----------------
    "P14": {
        "title": "偏离原因与数值关系不符",
        "symptom": "A股目标 33.8% 本就低于基准 40%，却写「破位封顶至基准」",
        "cause": "先判 |exec−base| 再判破位，且没区分「目标层下调」与「执行层封顶」",
        "fix": "01ed025：按 capped 标志区分两种情形",
        "invariant": "reason 必须与 (target, base, exec) 的数值关系一致",
        "files": "macro_v2.py",
    },
    "P15": {
        "title": "破位减仓后重新归一，减仓变成加仓",
        "symptom": "破位资产执行权重超过基准，看起来在逆势加仓",
        "cause": "减仓释放的权重被按比例分给其他资产",
        "fix": "01ed025：破位不超配，减仓部分留现金",
        "invariant": "破位资产 exec ≤ base；执行权重合计 ≤ 100；风险资产 + 现金 = 100",
        "files": "macro_v2.py",
    },
    "P16": {
        "title": "强破位与普通破位共用分支，一次性全额执行",
        "symptom": "均线、MACD、布林三项全破，仍按目标权重全额执行",
        "cause": "只看 valid/invalid 两态，没有分步执行",
        "fix": "01ed025：强破位只执行目标权重的 40%",
        "invariant": "三项全破时 exec ≤ 0.4 × target",
        "files": "macro_v2.py",
    },
    "P17": {
        "title": "目标权重逐项取整后不闭合",
        "symptom": "四类资产目标权重合计 99.4%",
        "cause": "先取整再相加，误差累积",
        "fix": "归一化到 100 后再保留一位小数",
        "invariant": "因子可用时目标权重合计落在 100±0.5",
        "files": "macro_v2.py",
    },
    # ---------------- 行业 ----------------
    "P18": {
        "title": "行业裁决列表混装 dict 与原对象",
        "symptom": "前端渲染观察池报 x.name is undefined",
        "cause": "watch / trade 列表一处塞 _brief() 结果、一处塞原始 item",
        "fix": "01ed025：统一走 _brief()",
        "invariant": "四个列表元素必须全是 dict 且带 name；events 全是字符串",
        "files": "macro_v2.py",
    },
    "P19": {
        "title": "双确认为 0 时仍输出行业结论",
        "symptom": "没有任何可执行标的，首页仍给一行行业结论",
        "cause": "只有可执行清单为空时没走到无观点分支",
        "fix": "01ed025：五类输出，双确认为 0 明确输出「无观点」",
        "invariant": "可执行为 0 时 verdict 只能是 observe / no_view；可执行非空时必须是 executable",
        "files": "macro_v2.py",
    },
    "P20": {
        "title": "宏观阶段与增长轴冲突时不降级",
        "symptom": "增长轴下行，行业仍按「复苏初期」给出可执行清单",
        "cause": "阶段映射只看卦限编号，不看增长位",
        "fix": "01ed025：conflict 时整体降级为观察",
        "invariant": "conflict=True 时可执行清单必须为空且给出冲突说明",
        "files": "macro_v2.py",
    },
    # ---------------- 库存 ----------------
    "P21": {
        "title": "涨价贡献的库存上行被当作累库",
        "symptom": "PPI 大涨带动名义工业增长，被判「主动补库」",
        "cause": "库存用名义工业增长代理，没有扣除价格贡献",
        "fix": "01ed025：price_driven 标记 + 文案提示不等同累库",
        "invariant": "价格贡献不小于需求贡献且库存上行时，必须标 price_driven 并提示不等同累库",
        "files": "macro_v2.py",
    },
    "P22": {
        "title": "方向待定时仍输出库存阶段",
        "symptom": "需求或库存方向「走平」，仍给出「主动补库」并据此定仓位",
        "cause": "死区内的变化被当成方向参与四象限映射",
        "fix": "c90f467 / 01ed025：任一方向未定即输出不可判",
        "invariant": "任一方向为 na/flat 时 available=False 且 unjudgeable=True",
        "files": "macro_v2.py",
    },
    "P26": {
        "title": "强破位按「目标四成」执行时可能超过基准",
        "symptom": "目标 38%、基准 15% 的商品，强破位后执行 15.2%，比普通破位的 15.0% 还高",
        "cause": "分步执行只按目标比例算，没有再和基准封顶取小",
        "fix": "本轮：exec = min(round(target×0.4, 1), base)，并在原因里区分是哪条约束生效",
        "invariant": "强破位执行权重必须同时满足 ≤ 0.4×目标 与 ≤ 基准；执行比例随破位程度单调不增",
        "files": "macro_v2.py",
    },
    "P27": {
        "title": "阈值正好落在浮点误差外，边界值判反",
        "symptom": "DR007 恰好高于 OMO 15bp，却被判成中性",
        "cause": "(1.55−1.40)×100 在二进制里是 14.999999999999991，与 15 比较落到另一侧",
        "fix": "本轮：spread 先取整到 0.1bp 再比阈值，price_leg 与卦限共用同一口径",
        "invariant": "整数 bp 的偏离必须落在确定的一侧，不受浮点表示影响",
        "files": "macro_v2.py",
    },
    "P28": {
        "title": "日频指标跨月领先，卡面与增长轴取到不同交易日",
        "symptom": "螺纹钢卡面显示 3052（12-01），增长轴写 3046（11-30），同一指标两个数",
        "cause": "指标字典的日频一律取最新一条，而增长轴第三票按「当月最后一个交易日」取；"
                 "日频序列比月频轴早跨月时两者就分叉了",
        "fix": "本轮：rb 在指标字典里锚回月频轴的月份，取该月最后一个交易日",
        "invariant": "日频数据跨月领先时，指标字典与该指标所在的轴必须取同一个交易日的值",
        "files": "macro_v2.py",
    },
    # ---------------- 抓数与运维 ----------------
    "P23": {
        "title": "tqdm 进度条写 stderr，被抓数任务当成失败",
        "symptom": "抓数成功，页面仍显示红色「抓取失败」",
        "cause": "stderr 一律当错误累积",
        "fix": "88c7626：只有退出码非 0 才把 stderr 当错误",
        "invariant": "退出码 0 ⇒ error 为空；退出码非 0 ⇒ error 非空",
        "files": "lib/fetchstatus.js, server.js",
    },
    "P24": {
        "title": "残缺快照覆盖旧数据",
        "symptom": "境外 runner 只抓回 19/43 条仍提交，线上看板整块消失",
        "cause": "定时任务没有完整性门槛",
        "fix": "c6e2498：低于上次 85% 保留旧快照",
        "invariant": "new < 85% × old 必须保留；结果对 new 单调；没有旧基准时接受本次",
        "files": "guard.py, .github/workflows/refresh.yml",
    },
    "P25": {
        "title": "货币网跨月查询静默返回空",
        "symptom": "DR007 整条序列为空，资金价格退回 SHIBOR 代理",
        "cause": "FrrHis 接口单次跨度超过约一个月返回 0 条，不报错",
        "fix": "01ed025：按月拉取 + 缓存",
        "invariant": "任意年月生成的查询窗口跨度 ≤ 31 天且从 1 号开始",
        "files": "guard.py, fetch_data.py",
    },
}
