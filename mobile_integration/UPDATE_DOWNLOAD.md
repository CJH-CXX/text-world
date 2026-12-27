# 公共更新通道：前台下载服务

仅用户点击“下载并验证”才会请求 GitHub 公共渠道；不使用 API Key，不携带世界数据、账单，不调用付费模型。现有 TW-release-1 清单格式、releases-next/、com.lumen.textworld.next 签名与版本验证均保留。

## Android UI 契约

- `GithubUpdate.check()` 只读取公开 `latest.json`。页面检查版本使用 `GithubUpdate.installedVersion(context)`。
- `UpdateDownloadService.start(context, release)` 从前台 Activity 的明确点击调用，返回是否启动新作业。重复点击不会创建第二个并发作业。
- `UpdateDownloadService.status(context)` 无网络、返回持久状态的 `phase`、`downloaded`、`total`、`verified`、`versionCode`、`message`、`percent()`、`active()`。只显示实际已写入的字节，及分块和完整 APK 核验阶段；全部下载到 100% 不代表校验已通过。
- `UpdateDownloadService.cancel(context)` 中断当前网络流，保留已验证分块；`retry(context)` 由用户点击触发，重新核验缓存中的大小和 SHA-256，已通过的分块不重复请求。未验证的分块从头下载。整包式单文件没有分块时只能在完整验证后复用。
- `GithubUpdate.installer(context)` 必须由用户明确点击，重新核对缓存 APK 的完整 SHA-256、大小、包名、实际安装版本和签名后返回系统安装器 Intent。系统仍要求用户确认安装、可能要求允许来自此来源的安装。不会自动启动安装器、不会静默安装。
- UI 可在可见时每 500–1000 ms 查询状态，返回应用时直接恢复显示。通知点击仅打开应用，不自动安装。

Manifest 需声明 FOREGROUND_SERVICE、FOREGROUND_SERVICE_DATA_SYNC、POST_NOTIFICATIONS 并注册未导出的 dataSync service。Android 13+ 可由界面明确请求通知权限；拒绝不会阻塞前台服务，系统通知抽屉可能不显示进度/完成通知，但应用状态依然可查询。Android 14 目标需正确声明 dataSync 类型。前台服务与 Activity 生命周期分离，在普通切换应用、熄屏或 Activity 重建时不取消下载。系统强制停止、厂商省电杀进程、用户从系统任务管理器停止服务或缓存清理时，无法保证继续；下次显式重试会重新核对剩余分块，不自动在后台重启或发起新下载。网络断开/限流/校验失败同样可手动复试。

私有缓存上限：单 APK 100 MiB；分块单片≤2 MiB、最多128片；清单≤64 KiB。只保留本次发布指纹的验证分块，合并 staging 和最终 APK 在 app 私有 cacheDir。包名和证书必须与当前安装的 next 应用完全相符，旧签名/旧通道不能交叉更新。

测试：`tests/UpdateChannelTest.java` 和 `tests/UpdateDownloadProgressTest.java` 通过合成 HTTPS 模拟器（非远程 GitHub）、实际磁盘读取/写入/校验校验真实字节和阶段、取消/重试、缓存破坏、每片和总摘要错误、错误长度及重定向；Android SDK 编译。真实 Android 后台/通知/系统安装器的设备生命周期需真机或模拟器评估，不将 JVM 合成测试冒充设备实测。
