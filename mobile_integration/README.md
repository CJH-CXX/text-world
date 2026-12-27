# 文字世界 · Android M9 内嵌版
应用包 com.lumen.textworld，versionCode 4 / 0.2.1-m9。Android 10+，arm64-v8a、x86_64 双架构。桌面/服务器不是依赖。本分支保留原 M9 代码不动，且不会覆盖 v0.1.1 的简易世界；旧档只读查看，可继续用同签名安装新版。不要在失去签名时建议用户卸载以覆盖：那会删除本机存档。
## 运行
首次启动 APP 在私有目录解包 **Python 官方 CPython 3.14.11 Android runtime**、原 M9 Lite、创世与 ANE 模块。通过 JNI 同进程串行调用；不监听任何 TCP 端口。默认离线规则（真实计算与 SQLite，零模型请求）。从发现进入题材→预览开篇→明确确认，新档随后自动保存。不需要电脑、API、GitHub 登录。
- 标准单总代理/真实按需独立 NPC 共享一份 SQLite；同一存档可切换；玩家不行动时选择等待，场外 NPC 可自行决定或执行规则。
- 自由说话可选在场对象；支持眼前可执行的结构化行动，以及“取水”“休息”“去药田”“对许清说：……”等有限自由输入。未识别意图不会假装成功。没有无条件突破、万能商城或任意文本动作求解器。
- 系统世界才显示真实任务与有限补给：在补给站取水→领取贡献→用有限库存兑换；重发同请求不会重复支付。无系统世界不显示系统；并非整个宗门养成/抽卡/战斗已完成。
- 默认正文以 ANE 已结算事实、玩家权限范围内的文字生成；保留原始台词、支持个人反馈和部分阅读偏好。不把未确认生成文算作优质范例，不显示他人私有心理。可手动请求一次受事实约束的文学润色（未通过引用/语法检查会明确显示保留事实版本，不改世界）；无素材时可回顾历史或继续行动。
- 设置→输入 DeepSeek Key→「验证并启用」。使用 Android 受信任根证书 + HTTPS 向官方 /models 验证并优先选择账号列出的 deepseek-flash、deepseek-v4-flash 或 deepseek-chat；验证不生成内容。在线时 M9 才会提交真实决策请求。凭据仅在进程内存，不进存档、日志或更新包；不自动重试/切离线。离线与在线清晰区分。每日本机请求硬上限含失败尝试，SQLite 记录返回过的实际 token；不把未知 token/金额当精确账单。还未实测付费 API、跨设备同步、按金额预算、SSE 或完整应用商店/签名发布流程。
- 应用只从公开仓库 CJH-CXX/text-world（main/releases/latest.json）匿名检查更新。支持完整 APK 或有序分块，验证大小、SHA-256、包名、版本及签名后才交给系统安装器。不会上传存档、令牌或素材。
## 构建/测试
源树中 mobile_integration/ 与 lite_engine/、genesis_system/、ane_engine/ 并列。Linux x86_64、Java 21、python >=3.12、zip、unzip。Android SDK Platform 35（android.jar）、Android build-tools 35.0.0、ECJ 3.39.0。官方锁定运行库见 notices/ 和 evidence/runtime-sha256.txt。可用 scripts/fetch_runtime.py 获取 NDK r28c 和两个 PSF 分发包（约 0.8GB 下载，另需解包空间）；已有时可直接使用 cache/。将 SDK 设为实际位置：
```sh
export BUILD_TOOLS=/path/to/sdk/build-tools/35.0.0 ANDROID_JAR=/path/to/sdk/platforms/android-35/android.jar
export ECJ_JAR=/path/to/ecj-3.39.0.jar TW_KEYSTORE=/secure/path/signing.p12
read -rs -p 'Signing password: ' TW_KS_PASS; echo; export TW_KS_PASS
python scripts/fetch_runtime.py
./build.sh
python tests/test_mobile.py
```
签名密钥不在源码包，自己的新签名只能用于新安装（或自己签过的同包升级）。APK 在 dist/。发布工程只含运行代码、原创教学种子和可公开的合成回归测试；开发用原始试验输入、角色会话、设备日志均不分发。
## 范围
第一版游戏循环而非 M0–M6 全部完成。固定模板不等于无限制任意小说自动解析；17 类可选不代表所有职业、题材、境界和领地系统已真实实现。动作为用户主动或同回合内的 NPC 推演；APP 关闭后不会后台偷跑。源码保留内核自身审计、各视角和调用限制；不能将单总代理的组合私有封包说成与多代理相等的隔离。无 Key 的实际付费模型语义效果/响应、同机安装授权弹窗、小米实机 UI 需要用户检验。请以 evidence/ 下实际通过记录而非技术预期为准。


## 0.2.1 新交互
- 开局可选免费离线规则或一次 DeepSeek 结构化创世。只有当你主动点“用 AI 构建并预览”和确认发起才会请求。先看地点、人物等公开摘要，再决定创建；模型错误不会造出一份成功结果。更多选项提供完整角色档案和多标签。
- 可用一次请求把自然语言提出为当下的、互斥的行动建议。候选不自动执行；人名、目标、资源、数量和当前场景与版本均重新核验。选择其中一项才结算，断线或离线走原来的直接操作。
- 可单独请求“润色本段”，检查身份视角、原话、已结算事件引用和表达约束。不能证明的新情节退回事实版本；不保证所有文学性，也不更改存档的事件。
- 手动的 Android KVM 自动化检查可在 CI 安装 ci/android-smoke.workflow.yml；从开源仓库根执行 bash mobile_integration/ci/android-smoke.sh。脚本使用临时测试签名，不发布产物、无需 GitHub 凭据或模型 Key。仅实际运行后才有设备测试结论。
