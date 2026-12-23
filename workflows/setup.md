在 ROOT 运行 uv sync --frozen，随后 LX doctor 检查本地环境。日常直接调用所需命令，CLI 自行复用会话和按需重登。仅排障时用 LX auth status 探测，keyring_enabled 只表示启用了自动取密。

首次使用或密码错误时让本人在交互终端执行 LX auth setup --user 学号，已有当前账号可省略 --user。由本人选择是否保存到系统钥匙串。如需二次认证或验证码，提示本人在终端运行 LX auth refresh。网络错误保留原会话，稍后重试只读命令。不要通过聊天索要凭证、读取钥匙串或在后台反复尝试认证。提交异常按提交工作流先回读。

每个账号单独设置 LEARNX_HOME。LX auth login --user 学号 切换账号并按需手动登录。LX auth forget 删除钥匙串密码，LX auth logout 清除会话并暂停自动重登。未登录时可检查本地缓存和已授权资料。
