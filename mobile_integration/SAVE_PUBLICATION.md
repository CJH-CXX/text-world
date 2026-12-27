# Android存档安全发布独立修复模块

真实Android 11故障由设备诊断定位为 `PermissionError(errno=13)`，V029 `world_backup.py:463 os.link(stage,dst)`；不是原生哈希错误或外部世界解析错误。Android禁止应用硬链接；不要改SELinux或尝试绕过系统权限。本模块优先 Android API30+ bionic 的 `renameat2(..., RENAME_NOREPLACE)` 原子语义；API29 libc可能没有该符号，合法回退。

## 真实调用契约

原生 `_replay` 与外部初始化必须先真实逻辑验证（旧事件逐条因果重演、外部合法root实际初始化）、提交SQLite事务；然后显式：

```python
from save_publish import seal_sqlite, publish_new, recover, is_publish_pending
verified = world.kernel.verify()  # 应用本身的原有真实内核校验，不能绕过
expected_tip = seal_sqlite(world.kernel.db)  # 完整checkpoint和DELETE模式；完整性校验
world.close()  # 全部连接关闭，暂无-wal/-shm/-journal
published = publish_new(stage, root, expected_tip=expected_tip,
    blocked=lambda identifier: is_blocked(root, identifier),  # 只负责已有墓碑，不递归调用发布锁
    cancel=event_cancelled, preferred='rename_noreplace', allow_reservation=True)
identifier = published['id']
# 这里已完整成功发布，先消费一次性预览token/真实记录id。
# 随后暂存清理失败也不能变成导入失败或诱发重复确认。
```

`stage` 必须是 `root/.<hidden-temp>/world.sqlite`，同私有目录同文件系统，非符号链接。`seal_sqlite` 不隐式提交未完成事务；返回 `(revision,tip_sha256)`。`publish_new` 在闭库后独立只读校验SQLite完整性、逐事件哈希和末端，检查stage身份/大小/内容，fsync文件。返回 `{id,method,directory_synced,staging_directory_synced,warnings}`。目录fsync失败若发生在完整atomically published目标之后，返回真实发布已完成和显式持久性警告；不能宣称断电必定持久。取消只在提交点之前检查。

`preferred` 支持 `link`（host优先）, `rename_noreplace`（Android优先）和 `reservation`（测试/已证实原子操作皆不可用时）。`renameat2` 仅使用libc官方语义，不硬编码平台syscall号。两类原子no-replace都不可用、且未开启下述受控fallback时明确失败，不创建假世界；普通`os.rename`绝不是无覆盖替代。

## API29 fallback的必要集成约束

`allow_reservation=True` 只应在**所有本应用同私有root的存档创建、原生导入、外部导入**都使用同一`publish_new`跨进程flock，且所有`world_shelf`枚举、`wpath`、直接导出/删除打开等都调用 `is_publish_pending(root,id)` 的版本开启。启动时 `recover(root)`。没有`renameat2`时不存在便携的“只替换这个特定inode”原子CAS；受控fallback的无覆盖保证依赖私有权限和本应用所有写者遵守同锁，不能对恶意绕行锁的同UID写者做超出真实能力的承诺。

fallback过程：
1. 持锁随机UUID，检查现存路径（含symlink）与删除墓碑，绝不覆盖旧名。
2. 写入并耐久化隐蔽规划marker（只包含随机token、id、预期stage身份/文件SHA/大小/事件tip，不含正文/密码），先fsync目录；如果目录不支持fsync，宁可失败，不创建可能失去marker的可见预留。
3. `O_EXCL`为最终ID创建独占预留，写唯一token、fsync，另记录该预留inode与token的耐久marker。
4. 持同锁、重新核对stage与真实自身预留inode/token，不符合拒绝；仅对证明自己的预留执行同FS原子replace。未验证SQLite或预留文件必须由pending gate拒绝上架/打开。
5. 核对新目标真实原验证inode、大小和完整SHA，fsync root及源目录；已提交后清理marker和暂存。完整提交后附加清理失败仍报告真实id与警告。

`recover(root)`返回 `[{id,status,visible}]`，只删除能严格证明自身（耐久inode+token）的未完成预留；若真实进程恰好死在`O_EXCL`后、记录inode前，不能证明该未知空inode属于本程序，**不删除**，保持隐藏并报告`unresolved_reservation_kept`。已经完整发布的目标按原stage identity/sha验证、保留，清理marker。遇到未知旧SQLite完整头保留，不尝试覆盖或清除。隐藏暂存目录本身不会进入书架；正常调用者仍负责关闭/清理自己的临时目录，崩溃可残留隐藏暂存，不因猜测而删其它数据。

## 验证边界

```sh
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest -v test_save_publish.py
```

14项真实Linux/SQLite/文件系统测试：实际link和renameat2无覆盖、模拟Android权限拒绝后实际renameat2、两者均不可用、真实O_EXCL fallback、两个独立子进程UUID碰撞、规划后真实出现老目标、墓碑过滤、闭库侧车和末端不匹配、取消、未知inode保留、postcommit异常、目录fsync不支持，以及四种真实子进程os._exit故障恢复。这里是真实进程死亡注入，**不是实机断电试验**。Android真实修复仍须从同一独立版本APK完成设备原生+外部导入确认、重开、书架及返回回执验证。原V029、V030、V031发布文件均不在本独立模块修改范围内。
