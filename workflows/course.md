若用户指定缓存、离线或演示，只执行 LX course list、LX hw list、LX hw show ID 和 LX course context CID 等本地操作，跳过 sync、prepare 和认证。用 show 的 task 和 workspace 恢复；缺题目或教材时说明具体缺口，不推测内容。

先 LX sync，单门课用 LX sync --course "完整课程名或 ID"，需要课件加 --materials。检查 warnings；失败的课程可能保留旧记录。LX course list 查询已缓存的课程。LX hw list --pending [--due-within 7d] 返回未交记录，按北京时间区分已过期、截止未知和可处理项目。自然周按实际日期筛选，勿把滚动七天当成本周。LX hw show ID 查看详情缓存。

LX course context CID 返回课程目录、配置、记忆、课件与近期交付物。公告在根目录 announcements.yaml。已有本地资料经用户指定后用 LX course link CID --path "目录" 关联；linked 是只读参考，不移动文件。用户明确的长期偏好写入 MEMORY.md；课程规则与教材索引写 COURSE.md。保留已有内容和来源日期。LX feedback sync 同步文字批改，LX hw prepare ID 取批改附件到 feedback/。将可复用反馈按作业 ID 去重写入记忆；不要把某次作业要求推广到所有课程。
