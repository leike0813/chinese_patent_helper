# Proposal

## Why

申请助手的转换和核验流程目前只覆盖发明。实用新型需要核对产品结构、必需附图和摘要附图。外观设计使用独立的图样与简要说明分册。

## What Changes

- 支持普通国内实用新型和外观设计首次申请的本地制稿、转换、请求书填报及草稿核验。
- 外观设计覆盖整体、局部、相似设计、成套与组件产品、静态和动态界面，以及适用的三维和视频附件。
- 转换命令接受申请类别选项，继续支持现有发明调用。

## Capabilities

### New Capabilities

- `utility-model-filing-preparation` 提供实用新型文书、附图和请求书准备流程。
- `design-filing-preparation` 提供外观设计图样、简要说明、请求书及媒体附件准备流程。

### Modified Capabilities

- `filing-document-rendering` 从各类别的 Markdown 或 DOCX 审定稿生成申请产物。
- `cnipa-xml-conversion` 按类别写出对应的电子申请分册。

## Impact

涉及发布包中的 Skill 指令、模板、读写脚本，以及官方样稿、校验记录和测试。开发核验使用国知局官方编辑器和获授权的合成草稿。
