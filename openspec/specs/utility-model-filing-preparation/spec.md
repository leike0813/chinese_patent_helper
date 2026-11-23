# utility-model-filing-preparation Specification

## Purpose

将有来源依据的产品形状、构造及其附图整理为中国国内实用新型专利电子申请材料，并按相应类别核对四个分册及请求书。

## Requirements

### Requirement: 准备实用新型文书及必需附图

Skill SHALL 按源材料组织说明书、权利要求、摘要和连续编号的产品结构附图，在请求书填报资料中以现有附图图号指定摘要附图。

#### Scenario: 产品结构图缺失
- **WHEN** 交底描述产品结构但缺少必要附图
- **THEN** 交付可用工作稿并记录缺图及恢复条件
