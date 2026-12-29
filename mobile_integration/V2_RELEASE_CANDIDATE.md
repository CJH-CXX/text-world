# 文字世界 V2 候选版验收

本分支准备 2.0.0-m9（versionCode 18，Android 10 及以上），保留包名 `com.lumen.textworld.next` 和应用私有目录。应用仍从公开 main 匿名检查更新。不要把本开发分支的历史分片或清单发布到 main。不要卸载用户设备上的正式版。

## 已核对的来源

|用途|不可变提交或文件|可复核证据|
|---|---|---|
|V2 开发基线|[9a147e0](https://github.com/CJH-CXX/text-world/commit/9a147e09719f16260b7949395d3fccd76ec9cc75)|[Android KVM 52232635876](https://github.com/CJH-CXX/text-world/actions/runs/52232635876) 成功，图标导航、阅读与输入法、系统兑换与研读、书架、世界意识、原生和便携导入均执行。该次版本码仍为 17，覆盖测试从 0.2.7 起步。|
|0.3.4-m9 正式版，版本码 17|[00bb6c9](https://github.com/CJH-CXX/text-world/tree/00bb6c9b1a873c02ac9d7097a483da16b47a47d1/releases-next)|已核验 19 个分片和整包，arm64 共 19,498,587 字节，SHA-256 为 `92523350aef09f1850d96636f666fbedd8aacf156aa3dab3c189133e84864240`。|
|0.3.4 源码包|TextWorld_M9_0.3.4_src.zip|SHA-256 为 `4febb7a0f759915bb025166e3493eb8cbe6998ebf4aece48938d5d2a2d483b18`。|
|原应用公开签名证书|apksigner 验证生产 APK 的 v3 签名|SHA-256 为 `98cad21e14a6a56027fed9f2cc9456b24edceac7b0445e243c7159ad14bfced4`。|

## 构建与更新安全

使用 [编译说明](README.md) 准备锁定的 SDK、ECJ、NDK 和 Python 运行库。在 mobile_integration 下执行 `bash build.sh --unsigned` 生成已对齐的通用版及 arm64 待签名文件。该模式不访问签名材料，不写更新清单。运行 `python -B scripts/source_bundle.py --dev-checkpoint` 可生成独立候选源码包。

`scripts/release_identity.py` 从 AndroidManifest 读取版本并检查更新器常量。发布前用 `python -B scripts/public_manifest.py --verify-only <已签名的arm64包路径>` 检查实包身份、架构、完整签名和唯一的原版签名证书。临时 QA 构建只允许验证模式，误删 QA 标志的异签包也会被拒绝。正式签名渠道尚未确认。现有发布工作流仅拼接、校验和分发已签包，不能代替原签名服务。

## 回归范围

- 从公开 0.3.4 arm64 包和候选包直接解出游戏运行代码。用 `python -B tests/v2_upgrade_replay.py <旧APK> <候选APK>` 在三个独立 Python 进程中验证旧版创建、升级、重启。只对本次临时创建的 SQLite 世界操作。核对两个世界的逐条事件、内核状态、时间、已读剧情、归档和恢复、写作偏好、领奖幂等性、作者设定独立采纳与回退及继续行动。外部网络禁用。
- Android 设备验收由 `ci/android-smoke.sh` 在独立临时 KVM 模拟器上运行。分别用固定 SHA-256 的 0.2.7 与 0.3.4 源码和候选版生成同一临时签名的测试包。两轮各自先创建真实测试世界，再执行 `adb install -r`，期间不卸载、不清数据。检查新旧运行库目录、合成加密凭据、阅读偏好、事件哈希和独立导入。0.3.4 另查旧礼包、世界时钟、剧情历史、重发请求与继续行动后的进程重启。组间只回收本次临时模拟器上的测试包。
- 本地候选构建已通过 SDK 35、ECJ、D8、两种 ABI 的构建和包内回归。0.3.4 正式 APK 内嵌运行代码跨进程回放通过。临时签名包在保留或移除 QA 标志时均不能生成正式更新清单。候选的 Android 覆盖升级以对应提交的 KVM 结果为准。

## 发布前仍需完成

在受控签名环境使用原证书签署 arm64 包，验证正式签名和哈希，再用隔离 arm64 设备从 0.3.4 正式安装包覆盖升级。测试机只使用临时世界。没有使用用户存档、真实 API 密钥或付费模型，未验证在线内容质量或厂商系统的安装授权行为。不能把临时签名 QA 包、待签名文件、源码或模拟器结果作为正式可升级安装包。
