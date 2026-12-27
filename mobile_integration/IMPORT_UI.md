# V029：导入与接续 / 历史档案（独立 Android 补丁）

## 用户流程

书架原“导入”入口→三个明确类型：原生 TextWorld 备份、外部 JSON（portable-world/1 或支持的外部结构）、自然语言 TXT/MD。只经系统选择器获取一个 content:// 文档，严格 UTF-8，16 MiB 上限。读取时显示实际字节和可信总量；提供方未返回/错误的总量时仅显示实际读取量。后端按真实解析、映射和校验阶段发信号，不用计时器模拟百分比。原生迁移步骤标不适用，必须由真实临时事件重放验证。

外部 JSON 与原生预览始终本机完成。自然语言默认本机核对；只有选定文件后、已启用经验证的 DeepSeek Key、用户明确点“允许本次 AI 解析（可能计费）”才带本次 online/key/model。说明原文将分段发送、可能扣费；未启用 API 的本机结果如果缺事实，明确待补充，不能确认。API 失败或状态不全时不伪造成功，不自动重试，不回填密钥到 DTO。用户仍可取消预览、选择结构化资料。

后台真实返回校验过的来源指纹、当前节点、世界名、主角、章号/标题、人员记录、原文/摘要/缺失/未知计数及警告；未知数字显示未确认，不将原文数量等同当前章节。确认按钮只在 can_confirm=true、四真实阶段通过、原文件 SHA256 匹配且 host opaque token 有效时出现。确认提交 token+digest+confirmed，最终仅 status:imported 与合法新 ID 才打开新存档；后端保证不覆盖旧世界。未得到保存回执时提醒核对书架，不自动重新确认。

“历史档案”是独立只读全屏原文阅读器，仅 portable_world=true 时在剧情页显示低权重入口。页内连续平铺、目录切换、原文/摘要/缺失/未确认明确标记；按服务器真实章节号与标题显示，没有号不补。正文直接显示来源字符串及段落换行，不调用 ANE、不解析 HTML、不生成未提供的章节。分页只读，不把历史一股脑贴进当前剧情。没有原文的条目不能误标“原文”；摘要不是原文。接续初始状态显示“接续档案”，隐藏针对原接续锚点的重写按钮；原档未执行选择折叠为“原档待选 N 项”，选择仅填写行动输入框（不覆盖未发送草稿，不用档案旧行动 ID），再次发送才经过最新场景的普通行动/风险确认结算。已实际开始续写后根据后端 can_continue_import=false 不再显示旧待选。

## 集成到正式 V029 mobile_integration 根

复制以下**新增** Java 文件至 `app/src/com/lumen/textworld/`：
- ImportProtocol.java
- ImportFlow.java
- ArchiveReader.java
- ImportedSceneUi.java

`main_story_integration.patch` 只修改 MainActivity、StoryFlow，已在独立完整 V029 拷贝执行 dry-run/apply 并用 Android SDK 真实 Java 编译。由移动集成负责人最后合并当前树；遇到并行差异手动套对应小块。原 V028 release 树未修改。

- MainActivity: onCreate 创建 ImportFlow；原书架导入函数改走 imports.show()；onActivityResult 首先分发 1431/1432/1433，旧 OPEN 不能绕开预览直接落档；onDestroy dispose。
- StoryFlow: drawTurns 加 ImportedSceneUi.header，当前合法 action 列表前加 ImportedSceneUi.suggestions；fillImportedChoice 只写编辑框。初始导入 checkpoint 隐藏重写，不影响后续正常章节重写；其他世界不加导入控件。
- 现有原生导出、历史正常剧情、用户已验证 API 设置均保留。原生恢复仍由原 world_backup 做完整验证；UI 不自己读数据库。

## 实际桥接协议

`portable_preview`:
```json
{"op":"portable_preview","kind":"native_backup|external_json|natural","format":"json|text|markdown","content":"<所选UTF-8>","source_digest":"<实际原始字节SHA256>","online":false}
```
只有单文件授权 natural 可加 online:true,key,model。不加自动重试或后台 AI。

响应采用 portable_runtime 的真实 DTO：source_type, source_format, source_digest, requires_confirmation, can_confirm, requires_input, uses_model, stages[{id:read/parse/migrate/validate,status:done/blocked/skipped}], token（ready 才有），title, player_name, current{chapter,chapter_title,date,location,mode}, major_people, history_count, history_counts, chapter_count, actor_count, named_npc_count, warnings, missing_fields。native 可 migrate skipped；不明阶段不可确认。自然语义解析仍需用户最终确认实际结构化事实。

实际 stream 事件 `{"schema":"tw.mobile.stream/1","type":"phase","stage":"reading|parsing|mapping|validating|ready|importing|world_created"}`。自然分段时 parsing 的 completed,total（runtime 历史字段名；当前对应正在处理的段序号）显示“正在解析第 i / n 段”，不误报已完成数量。最终 READY 只有 DTO 校验、digest/token 后才可确认。

`portable_confirm`: {token,source_digest,confirmed:true,mode:"ultra"|"multi"}；返回 status:"imported",id（合法新 UUID hex）。准备阶段与提交分离，未确认不触发持久新世界。

`portable_history`: {id,offset,limit}，只读 page 或 history_page，items 每条 chapter,title,date,kind,text（chapter/title/date 可空，text 未提供时 null）+来源，next_offset。固定 8 条页申请，不拼装未提供段落。
`read`: portable_world (严格 bool)，portable_continuation {can_continue_import,checkpoint,pending_choices[{id,text,status:"pending_not_executed"}],continuation_revision,source_digest,...}。UI 不将 pending ID 直接发送为行动。

## 实测和边界

- 真 Android SDK android-35 + Eclipse ECJ Java 8：新增四文件及完整 Android app（精确集成补丁应用于独立 temporary v029 copy）编译通过。无 Android 真机/KVM/仪器测试在本模块中声称完成；移动集成负责人另做签名和实机验收。
- `tests/make_bridge_fixtures.py` 使用实际 portable_runtime 的离线 SQLite 流程：真实外部 JSON 预览+新增档、原生备份临时重放+新增独立档、错误摘要拒绝、原有档保留；自然文档本机 blocked + 显式单次 mock provider 测试另一路，原文精确提取，**未调用真实付费模型**。历史实际拥有四类（原文/摘要/缺失/未知）。全部为独立合成数据，不包含用户个人小说、原角色、密钥、账单。
- `tests/ImportProtocolTest.java` JVM 55 断言，实际桥 DTO、测量读取 UTF-8 SHA（含BOM）、正确/错误 total、大小、UTF8、取消、合法/非法 ready/token/digest、模型授权、四阶段、分页游标与缺失内容、原档待选安全；通过。
- `tests/test_import_ui_contract.py` 6 条合成静态契约检验，于此不替代手机 UI 实测。

测试复现（从 TextWorld 根，工具位置依环境）：
```sh
python mobile_integration/v029-import-ui/tests/make_bridge_fixtures.py mobile_integration/v029 /tmp/synthetic_runtime_dtos.json
java -jar toolchain/ecj.jar -nowarn -1.8 -encoding UTF-8 -cp toolchain/json.jar -d /tmp/import-jvm mobile_integration/v029-import-ui/app/src/com/lumen/textworld/ImportProtocol.java mobile_integration/v029-import-ui/tests/ImportProtocolTest.java
java -cp /tmp/import-jvm:toolchain/json.jar com.lumen.textworld.ImportProtocolTest /tmp/synthetic_runtime_dtos.json
python mobile_integration/v029-import-ui/tests/test_import_ui_contract.py
```

APK release, signing, public repository publishing and private original archive delivery are outside this isolated patch.
