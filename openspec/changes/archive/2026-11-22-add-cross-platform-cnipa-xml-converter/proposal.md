# Proposal

## Why

当前 Skill 在 Linux 已能组装申请 DOCX，XML 生成由 Windows 官方编辑器完成。官方数据规范和已导入过的合成样稿为跨平台转换提供了格式依据和可比对的结果。

## What Changes

- 添加本地 CLI，将官方模板的 DOCX 转成 CNIPA 电子申请 XML ZIP。覆盖两组合成样稿中的正文、权项、普通表格、位图附图和原生分式。
- 超出支持范围时指出对象及位置。出现输入或写入错误时保护原稿和既有结果。
- 两组合成产物经网页版草稿导入并核对分册后接入 Skill。请求书填报和整包预览继续通过办理系统。

## Capabilities

### New Capabilities

- `cnipa-xml-conversion` 将支持的五书 DOCX 转成可核对的电子文书 XML ZIP。

### Modified Capabilities

- `invention-filing-preparation` 增加跨平台转换路径，并按实际来源核验 ZIP。

## Impact

新增 Python CLI 和行为测试。纯文本路径使用标准库，附图和公式使用 Pillow 与 Matplotlib。Skill 的切换条件是两组新 ZIP 的网页版分册导入结果。
