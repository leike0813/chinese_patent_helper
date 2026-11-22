# Proposal

## Why

目前只有五书 DOCX 能进入电子申请 XML 转换。申请稿内容独立于 Word 和国知局分册格式后，可以复用同一份稿件生成两种产物。

## What Changes

- 将五书 DOCX 和结构化 Markdown 读入同一申请稿模型。
- 从该模型生成官方模板 DOCX、电子申请 XML ZIP，也可以单独生成其中一种。
- 保留现有 DOCX 转 ZIP 命令。两份 Markdown 路径产物通过网页分册验收后接入 Skill。

## Capabilities

### New Capabilities

- `filing-document-rendering` 从两种申请稿输入生成可编辑五书 DOCX 及 XML ZIP。

## Impact

新增本地命令、Markdown 读入和 DOCX 写出。复用现有 XML 序列化、模板及合成样稿。请求书填报和整包预览仍按当前办案流程核验。
