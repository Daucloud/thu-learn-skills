仅支持个人在线作业的首次单附件提交。确认题目不要求另填正文。已有提交不覆盖。先 LX artifact check ID，然后 LX submit preview ID；核对账号、课程、题目、截止时间、文件名和哈希。token 是预览指纹，不是用户授权。

用户已明确要求提交该目标且完成复核时，执行一次 LX submit execute ID --token 指纹；范围不明则展示预览并等用户确认。若任务变更，重新准备并审核。后台任务还需满足 [自动化](automation.md) 的限制。

有异常、超时或未回执时只能 LX submit verify ID，不重发。SUBMITTED 表示提交时间和附件哈希已核实，SUBMITTED_UNVERIFIED 表示有提交记录但附件未通过完整性校验，VERIFICATION_PENDING 表示仍需本人核对。报告状态、时间和 submission/receipt.yaml（存在时）。
