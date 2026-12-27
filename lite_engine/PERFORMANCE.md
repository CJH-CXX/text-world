# V0.2.2 增量验证与事件窗口适配（可选，不替换既有内核）

此前每回合从 SQLite 读取、解析和重放所有历史，多次完整哈希验证。叙事只写最近一批时也读取全部前缀。该实现使用原 Kernel.step，独立的 FastKernel 在受信任连接缓存已经验证的全状态与 canonical prefix hash；追加事件只验证、解析并应用新后缀。没有第二套存档格式，不信磁盘缓存。保留原对外 records() 列表，返回独立副本；窄读取须改用 revision()/record_at()/records_range()。原版项目未修改。

## 使用
    from performance import FastWorld, VerifiedWorldPool
    from contextlib import closing
    pool=VerifiedWorldPool(2)
    with closing(FastWorld("world.sqlite",offline=True,pool=pool)) as w:
        r=w.player_turn("a",{"kind":"wait"},w.kernel.revision())
    # 之后同进程、同池再次打开，才会复用已验证缓存
    pool.close()

手机端应在单进程保留 pool（最多两个存档缓存），每次打开已有 .sqlite 以独占 lease 使用；新建 .pending + rename 继续用 LiteWorld 或非 pooled FastWorld。池在切换 Android 工作线程后仍可串行使用，禁止嵌套 lease；释放时清除模型 client，不留密钥。连接重新打开、SQLite 其他连接提交、未经适配器直接 SQL 修改（计入 total_changes）、旧前缀哈希变化，都重新验证整链或失败；不把未提交事务缓存为持久事实。池检查路径 inode/device，避免文件被替换后继续使用旧连接。模型调用期间另一有效写入会触发 stale guard。仍依赖应用私有目录与 SQLite 正常文件写入契约，不能防具有 root 权限的磁盘攻击、整条无密钥哈希链重写或宿主内存篡改。非正常文件级更改后须关闭 pool、重开全验。原普通 M9 不提供密码学签名保证。

## 宿主集成（有意不直接修改其他代理负责的文件）
- 已有档的 LiteWorld → FastWorld(...,pool=WORLD_POOL)；进程常驻 WORLD_POOL=VerifiedWorldPool(2)。create 的 staging 文件不池化。
- revision(k),record(k,seq) 两个兼容 helpers。将 len(k.records())、k.records()[0]、k.records()[-1] 对应替换为 revision(k)、record(k,1)、record(k,revision(k))。历史分页利用 records_range(after,n)，返回绝对区间。
- ANE Studio 原 render 中的 bound 先用 revision(kernel)，其 _subjective_facts 读取窗口用 narrative_rows(kernel,after,bound)，绝对行号保留，私有 B refs 不变；原 narrative.collect 可直接调用兼容 helpers collect(kernel,mode,actor,after,through)。必须保持视角与作者权限检查。FastKernel.collect 仍使用原叙事生成，前缀只保留抵达/环境/组织所需的最后状态；真实 source_hash 由原 canonical 序列增量计算，不是假哈希。
- genesis_system 的现有 system_command 与 panels 中仅用于计数、_ops 及 _water_evidence 的 rows=k.records() 可换成 rows=k.system_event_rows() if hasattr(k,"system_event_rows") else k.records()。此轻量投影仅包含实际水采集动作与系统收据；禁止用它作通用历史查询或模型内容。
- 打包签名/源码白名单增列 performance.py，测试为 tests/test_performance.py；不要分发本地 profile/临时数据库/路径。

## 正确性
纯 Python、无额外运行依赖、无网络调用。原 M9/SQLite 日志格式无迁移：已有 0.2.x 存档可直接使用，退出优化后原 Kernel 仍能读。缓存 reducer 与原 M9 保持精确回放契约，今后内核事件格式发生变更必须重新通过逐字段相等测试，否则使用原 Kernel。完成真实 120 轮对照，每轮事件、私有包、章节结果相同，检查首次/末次世界账本与 narrative source hash；验证历史游标、真实任务奖励、冲突防重、shock、分支、旧读取器、新连接、外部和同连接篡改拒绝、事务回滚和跨线程独占复用。详细证据见 perf_evidence。性能缓存不宣称回合复杂度严格 O(1)：当前人物全历史/记忆仍需要维护和复制，长历史阅读、首次打开仍需扫描；系统收据投影只减解析开销。手机实机耗时需另外验证。 

## 实测结果（Linux 云端，不是手机真机）
相同初始科幻/港区世界、相同等待动作、每组120回合，真实 SQLite 与原规则代理，终点 revision=121。测试中旧版每回合重新打开 LiteWorld，新版按 Android 设计从 VerifiedWorldPool 重新取得独占 lease；两者均执行真实状态变化。末轮单独启用 cProfile，故主要看末10轮中位数而非单次耗时。

| 层级 | 旧版总计 | 增量版总计 | 旧末10轮中位 | 新末10轮中位 |
| --- | ---: | ---: | ---: | ---: |
| 内核 player_turn | 32.5208s | 2.3393s | 0.6868s | 0.0276s |
| 原手机 Python 宿主（mobile.handle + 原面板/ANE） | 123.2504s | 49.4649s | 2.1950s | 0.7471s |

内核总时长约13.9倍改善，末10轮约24.9倍；仅替换 factory、尚未替换其他宿主窄读时的完整 Python 宿主总时长约2.49倍改善。源版第120轮 profile 845次 JSON 解析约占0.643s/0.868s，验证重复大事件解码的瓶颈；增量版末轮主要剩余成本为状态副本与私有记忆处理。旧版宿主还在重复读全部事件，下一步使用上述窄读取接口消除。所有时间含本机 SQLite 和调度波动，不当作手机帧率、真实 API 响应速度或绝对承诺。原数据、cProfile 与可复测脚本见 perf_evidence；公开源码若附脚本，应排除包含本地路径的日志。真实7项新增独立测试通过（再补：原 M9 无额外创世元数据的私有记忆/信念复现；模型决定与结算间外部篡改时拒绝追加）。
