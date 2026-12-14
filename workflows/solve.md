按 [课程工作区](course.md) 同步并定位作业。若多个候选且范围不明，列出课程、标题、截止日期让用户选。按 ID 先 LX hw show ID；已有提交或待核验先读 [提交](submit.md)，不重复交付。

1. LX hw prepare ID。读取 task.description、当前 inputs、COURSE.md、MEMORY.md、config、相关公告和历史样例。仅取必要章节，排除当前作业的旧成品。把原题映射为小问、必交文件、格式和验收清单。核对教师关于独立完成和工具使用的要求。
2. LX hw phase ID IN_PROGRESS。中间产物存 working/；保留 input/ 不变。按需用 [Word](../recipes/word.md)、[计算题](../recipes/math.md)、[代码与其他报告](../recipes/other.md)。资料不足先完成独立部分，记录缺口到 review/notes.md，LX hw phase ID NEEDS_INPUT；补齐后从该记录恢复。
3. LX hw phase ID REVIEWING。独立对照原题逐项复核，运行适用的测试或渲染，记录依据、实际完成的检查、未决项到 review/notes.md。旧成品保留，用新版本名写 output/。只检查时不修改原文。
4. 对已实际核对通过的单份最终文件执行 LX artifact register ID "绝对路径" --reviewed。未核完不加 --reviewed。多文件按要求分别交付，仅当老师允许时打包明确清单为一个 ZIP。报告文件链接和未决项；提交走 [提交工作流](submit.md)。
