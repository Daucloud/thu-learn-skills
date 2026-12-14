仅用户要求定时时使用宿主调度工具；明确时区、频率和课程，宿主不支持时提供提示词。默认只同步，不替用户扩大授权。课程根目录 course.yaml 的 automation 由用户控制：auto_download、auto_solve、auto_review 必须显式为 true 才执行相应步骤。submission 默认 confirm；仅当用户已明确授权该课无人值守提交、课程允许、submission 为 auto 且全部检查通过时可走提交工作流。不得自行开启。

建议定时提示词：“用 $thu-learn 同步本学期作业；按授权课程的 automation 配置处理。跳过已提交、待核验和未变化的 READY；对已准备项目重新 prepare 检查题目变化。遇到认证过期、缺资料、个人经历、未通过复核或提交冲突时停止该项，汇总需要本人处理的问题。”
