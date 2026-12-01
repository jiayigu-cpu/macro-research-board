# 已修 bug 的属性测试对照表

由 `python3 run_props.py --md` 生成，勿手改。

每个 bug 一条属性。属性不是「复现这个 bug」，而是「这一类 bug 不可能再出现」：
输入由 hypothesis 生成并收缩，断言写的是不变量，不是某一条历史数据。

| 编号 | 事故 | 根因 | 属性（必须恒成立） | 测试 |
|---|---|---|---|---|
| P01 | 库存周期显示「不可判」，卦限从 6 误跳 4 | align_monthly 把月份轴推到 PMI 已发布的月份，工业增加值/PPI 复制上期值参与 MA3 比较，差值 0.033 落进 0.05 死区 | 判定锚点所在月份，每条序列都必须有真实观测；在尾部追加结转月份不改变判定 | `p01_tail_padding`<br>`p01_anchor_never_ahead` |
| P02 | 拐点已出现两个月，轴仍显示原方向 | direction() 用 span=3 比较，等于跟半年前的均线比 | span=1 时方向必须等于本期 MA3 与上期 MA3 之差的符号；单调序列永不判「走平」 | `p02_span_one`<br>`p02_monotone_never_flat` |
| P03 | PMI 49.3/49.4 连续收缩、螺纹钢走弱、工业增加值环比回落，结论仍是「增长上行」 | 旧规则 `g = 1 if (均线上行 or PMI 连续两月>50) else 0`，任一票为真即上行，PMI 低于荣枯线完全不扣分 | 多数决单调性：两票为负且无更多正票时结论不得为上行；全票为负必下行；单票永不足以定方向 | `p03_majority_rule`<br>`p03_two_down_never_up`<br>`p03_pmi_below_counts`<br>`p03_single_vote_not_enough`<br>`p03_verdict_pure` |
| P04 | 三票 1:2 判下行，增长轴仍显示上行；三票打平时又沿用上月方向 | apply_stability 把 flat 解释成「维持原状态」，而三票打平也返回 flat：一是普通穿越要等第二期，二是打平的那一期会继承上月方向 | 增长轴方向恒等于三票多数决结果，任何外层都不得把 flat 重新解释为「维持」 | `p04_confirm_one_is_identity`<br>`p04_confirm_two_still_waits` |
| P05 | DR007 明明低于 OMO，卦限仍把流动性记成紧 | price_state_at 返回 neutral，映射表只认 loose/tight，neutral 落到 flat 记 0 | tilt 的符号必须与偏离 spread 一致 | `p05_tilt_follows_spread`<br>`p05_neutral_tilt_in_octant` |
| P06 | 增长卡写「环比回落」，增长轴写「动能改善」 | 卡片按最新一期环比、轴按 MA3 环比，两处各自计算同一件事 | read_cn 的趋势词与 direction 一一对应，且不含反向词 | `p06_word_matches_direction`<br>`p06_same_input_same_text`<br>`p06_level_positive_trend_negative` |
| P07 | 外汇储备「较上月 +12.00pp」 | read_cn 硬编码 pp 后缀 | unit 不是 % 且不是 PMI 时，read_cn 不得出现 pp | `p07_no_pp_for_non_percent`<br>`p07_point_and_pp` |
| P08 | DR007 显示「水平为正」，成交额也是 | read_cn 对所有指标都用 level 文案，水平没有正负语义的指标也被套上 | 不在白名单且没有 MA3 变化时，read_cn 必须为空串 | `p08_level_only_for_yoy`<br>`p08_yoy_keeps_level` |
| P09 | 投票用累计同比、页面展示 TTM 同比，同一个「贷款同比」出现两个数 | credit_cum_yoy 与 loan_ttm_yoy 同名同 ID | indicator_id 与中文名一对一，不允许两个 ID 同名 | `p09_names_unique`<br>`p09_loan_ids_split` |
| P10 | 价松量紧被抹成「中性」 | 旧逻辑把资金价格与信用数量加权成一个分数 | 九种组合标签两两不同；任一腿缺数据即不可判；价松量紧不得声称宽松已传导 | `p10_combo_injective`<br>`p10_na_is_undecidable`<br>`p10_loose_price_tight_credit` |
| P11 | 信用数量数据停在半年前，页面照常给「正常发布」 | quantity_leg 已标 stale，但 build_release 没读这个字段 | stale=True 时发布闸门必须含「滞后」原因；滞后超过 3 个月才算 stale | `p11_stale_threshold`<br>`p11_release_mentions_stale`<br>`p11_stopped_beats_degraded` |
| P12 | 只有社融可用时，指数仍以满权重发布，看不出来缺了 60% | 权重除以可用权重之和，缺口被悄悄摊平 | 每个成分权重恒等于设计权重；非直接占比 = 代理 + 缺失；超过 0.5 必须 stopped | `p12_weights_never_rescaled`<br>`p12_stop_threshold`<br>`p12_proxy_declared` |
| P13 | 历史政策曲线的水平随成分缺失情况漂移，与当期口径不一致 | policy_history 里 `num / den` | 输出值等于按设计权重加权的独立复算值 | `p13_history_matches_oracle`<br>`p13_history_not_inflated` |
| P14 | A股目标 33.8% 本就低于基准 40%，却写「破位封顶至基准」 | 先判 |exec−base| 再判破位，且没区分「目标层下调」与「执行层封顶」 | reason 必须与 (target, base, exec) 的数值关系一致 | `p14_reason_matches_numbers` |
| P15 | 破位资产执行权重超过基准，看起来在逆势加仓 | 减仓释放的权重被按比例分给其他资产 | 破位资产 exec ≤ base；执行权重合计 ≤ 100；风险资产 + 现金 = 100 | `p15_broken_never_overweight`<br>`p15_weights_sum`<br>`p15_exposure_recalc` |
| P16 | 均线、MACD、布林三项全破，仍按目标权重全额执行 | 只看 valid/invalid 两态，没有分步执行 | 三项全破时 exec ≤ 0.4 × target | `p16_strong_broken_steps` |
| P17 | 四类资产目标权重合计 99.4% | 先取整再相加，误差累积 | 因子可用时目标权重合计落在 100±0.5 | `p17_targets_sum_100`<br>`p17_targets_positive` |
| P18 | 前端渲染观察池报 x.name is undefined | watch / trade 列表一处塞 _brief() 结果、一处塞原始 item | 四个列表元素必须全是 dict 且带 name；events 全是字符串 | `p18_lists_homogeneous`<br>`p18_counts_match` |
| P19 | 没有任何可执行标的，首页仍给一行行业结论 | 只有可执行清单为空时没走到无观点分支 | 可执行为 0 时 verdict 只能是 observe / no_view；可执行非空时必须是 executable | `p19_verdict_matches_executable`<br>`p19_empty_is_no_view`<br>`p19_event_only_not_executable`<br>`p19_double_confirm_is_executable` |
| P20 | 增长轴下行，行业仍按「复苏初期」给出可执行清单 | 阶段映射只看卦限编号，不看增长位 | conflict=True 时可执行清单必须为空且给出冲突说明 | `p20_conflict_downgrades`<br>`p20_forced_conflict`<br>`p20_conflict_condition` |
| P21 | PPI 大涨带动名义工业增长，被判「主动补库」 | 库存用名义工业增长代理，没有扣除价格贡献 | 价格贡献不小于需求贡献且库存上行时，必须标 price_driven 并提示不等同累库 | `p21_price_driven_disclosure`<br>`p21_price_dominance_detected`<br>`p21_real_inventory_not_proxy` |
| P22 | 需求或库存方向「走平」，仍给出「主动补库」并据此定仓位 | 死区内的变化被当成方向参与四象限映射 | 任一方向为 na/flat 时 available=False 且 unjudgeable=True | `p22_undecidable_when_flat`<br>`p22_flat_demand_unjudgeable` |
| P23 | 抓数成功，页面仍显示红色「抓取失败」 | stderr 一律当错误累积 | 退出码 0 ⇒ error 为空；退出码非 0 ⇒ error 非空 | `p23_exit_status_property`<br>`p23_server_uses_shared_rule` |
| P24 | 境外 runner 只抓回 19/43 条仍提交，线上看板整块消失 | 定时任务没有完整性门槛 | new < 85% × old 必须保留；结果对 new 单调；没有旧基准时接受本次 | `p24_threshold`<br>`p24_monotone`<br>`p24_no_baseline`<br>`p24_bad_input`<br>`p24_workflow_threshold_in_sync` |
| P25 | DR007 整条序列为空，资金价格退回 SHIBOR 代理 | FrrHis 接口单次跨度超过约一个月返回 0 条，不报错 | 任意年月生成的查询窗口跨度 ≤ 31 天且从 1 号开始 | `p25_window_span`<br>`p25_bad_month`<br>`p25_leap_february` |
| P26 | 目标 38%、基准 15% 的商品，强破位后执行 15.2%，比普通破位的 15.0% 还高 | 分步执行只按目标比例算，没有再和基准封顶取小 | 强破位执行权重必须同时满足 ≤ 0.4×目标 与 ≤ 基准；执行比例随破位程度单调不增 | `p26_tiers_monotone`<br>`p26_strong_broken_capped_by_base`<br>`p26_reason_names_the_binding_rule` |
| P27 | DR007 恰好高于 OMO 15bp，却被判成中性 | (1.55−1.40)×100 在二进制里是 14.999999999999991，与 15 比较落到另一侧 | 整数 bp 的偏离必须落在确定的一侧，不受浮点表示影响 | `p27_boundary_is_deterministic`<br>`p27_two_representations_agree` |
| P28 | 螺纹钢卡面显示 3052（12-01），增长轴写 3046（11-30），同一指标两个数 | 指标字典的日频一律取最新一条，而增长轴第三票按「当月最后一个交易日」取；日频序列比月频轴早跨月时两者就分叉了 | 日频数据跨月领先时，指标字典与该指标所在的轴必须取同一个交易日的值 | `p28_daily_leads_monthly_axis` |

## 为什么这么测

- 属性测试跑的是「对所有输入」，所以换一份数据、换一年，结论仍然成立；
  示例测试只能证明「当时那条数据修好了」。
- 失败时 hypothesis 会收缩到最小反例，报错里直接给出能触发问题的最小输入。
- 登记表与测试双向对账（`tests/test_meta.py`）：表里有 bug 没属性会失败，
  属性引用了没登记的编号也会失败。
