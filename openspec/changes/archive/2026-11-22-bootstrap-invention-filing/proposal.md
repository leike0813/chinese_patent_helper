# Proposal

## Why

本项目需要把已有技术交底书整理成中国发明专利电子申请材料，同时保持技术内容和保护范围。官方编辑器的本地转换、PDF 预览和网页版分册导入已用样稿验证，可以据此建立首版 Skill 的交付契约。

## What Changes

- 建立 `chinese-patent-helper` Skill，覆盖中国境内自然人自行办理的普通发明专利首次电子申请。
- 将 Markdown 或 DOCX 交底书、已有附图及已确认的申请信息整理成官方模板工作稿、请求书填报资料、核验记录和官方 XML 压缩包。交付状态反映材料缺口、转换进度和已取得的预览证据。
- 保留原有技术特征、实施条件和备选实施方式。说明书及权利要求存在会改变技术含义或保护范围的歧义时，定位原文并请用户确认。
- 本期范围截至办理系统草稿预览。正式提交、实用新型、外观设计、PCT、分案和需要特殊手续或附件的申请另行办理。

## Capabilities

### New Capabilities

- `invention-filing-preparation` 提供普通发明专利申报材料的整理、官方格式转换和交付核验。

### Modified Capabilities

## Impact

发布目录为 `chinese-patent-helper/`，内含主指令、运行参考和官方模板资产。XML 转换依赖国家知识产权局提供的 Windows 编辑器及兼容的 Word 或 WPS。项目中已有合成样稿可复用为验收材料。 [官方 XML 转换与草稿导入实测](../../../references/官方XML转换与草稿导入实测.md)
