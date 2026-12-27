# V028 创建世界与备份界面

## 真实等待进度

- 保留原来三步表单，准备开篇和创建世界时原有草稿仍可阅读、不被替换；当前操作的原生按钮和编辑框临时禁用，避免重复 preview/create 请求。仅在实际异步任务结束后解锁、出现错误时仍保留草稿。
- 在固定底部 dock 显示按主题着色的 Android 原生不定进度动画（indeterminate ProgressBar）。不使用计时百分比、编造速度或 ETA。准备开篇阶段明确尚未创建；实际创建回执确认世界写入；真实联网流式 phase 才显示世界已建立、生成开篇、收段落、核对最终正文。离线只做本机真实规则，不伪造模型进度。
- 实际保存成功才刷新书架、打开对应真实 ID。世界已保存但文学响应异常时提供打开这个已建档的入口，绝不自动重复提交旧 token。未得到有效回执时提醒用户先核对书架，保留原草稿以免无意创建重复存档。

## 备份确认

用户点击导出/导入才出现与书架同一主题的圆角底部确认面板，取消/返回不会读写文件：

- 导出显示选定世界标题及准确 32 hex ID。备份可能包含该世界人物私密信息和隐藏剧情，提醒保存于信任位置。选择位置仍走个别 Android SAF `ACTION_CREATE_DOCUMENT`，不授予外部存储权限；不导出密钥、账单、全局偏好或世界意识问答。只导出副本，不改变原存档。
- 导入说明文件格式、16 MiB 校验上限、校验通过才新建独立存档，不覆盖旧档、不调用 AI。选择文件仍走原 `ACTION_OPEN_DOCUMENT`。读取、写入、真实后端存在性/归属校验与错误提示仍沿用 GameBackup 和 PythonBridge，界面不把文件选择器打开视作成功。
- 世界永久删除、归档、恢复、主请求worker与主题/阅读代码不变。

## 已验证

完整 V028 Java / Android API35 SDK ECJ 编译无 error（23 warnings）；原 GameBackupInputTest JVM 验证真实 UTF-8、emoji、空文件、畸形、精确16 MiB及超限皆PASS。
`tests/keystore/CreationLoadingInstrumentation.java` 实际 Android test-only 源码已用 API35 编译；它会启动真实 app，点击预览/确认进入，检查真实worker仍在处理时 native spinner 为不定进度、草稿值仍在原控件且禁用、重复tap不能再发请求，完成后必须实际且仅新增一个世界，零provider；实际底部导入/导出对话框取消保持原存档。`tests/v028_creation_transfer_device_flow.py` 的实际 AOSP DocumentsUI 测试脚本语法校验通过；在独立干净QA emulator新建合成世界、选择文件真实导出再导入，要求书架从1变2方通过。两个设备用例仍需移动负责人实际KVM执行，不把编译、脚本语法或host测试称作真实手机UI通过。

CI集成：把 CreationLoadingInstrumentation.java 加入现有同临时签名的 tests/keystore test APK 源数组；AndroidManifest.xml 注册相应 instrumentation，targetPackage=com.lumen.textworld.next，functionalTest=true。调用 `am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.CreationLoadingInstrumentation`。必须是离线 disposable AOSP emulator。SAF脚本需 fresh test install。不要修改正式APK签名，不在真实用户手机上运行这些用例。
