# DAD Skills

这是一套开箱即用的 skill 配置。按下面的步骤操作，大约 10 分钟就能完成，全程不需要命令行。

> **如果你已经有了趁手的 agent harness**（比如已经配置好、能正常对话的编程助手），不用重新安装：第 1–3 步可以跳过，直接打开 [SETUP_PROMPT.md](./SETUP_PROMPT.md)，复制里面的内容粘贴到你的助手里即可。下面教程里的 Pi / Pi Web 只是一个示例。

你需要准备：

- 一台 Mac（macOS 13.5 或更新）或 Windows（Windows 10 1903+ / 11）电脑
- 一个 DeepSeek 账号

---

## 第 1 步：获取 DeepSeek API Key

1. 打开 [DeepSeek 开放平台](https://platform.deepseek.com/)，注册并登录。
2. 在左侧菜单点 **API keys**，然后点 **创建 API key**。
3. 给这个 key 起个名字（随便写，比如 `dad`），点创建。
4. **立刻复制**这串以 `sk-` 开头的密钥，保存到安全的地方（比如备忘录）。页面关闭后就不再显示完整密钥。
5. 确认账户里有可用余额：左侧菜单 **充值**，按需充值即可。

> 注意：API Key 相当于你的账户密码，不要发给别人。

---

## 第 2 步：安装 Pi Web

打开下载页面：[github.com/gugu-py/pi-web/releases](https://github.com/gugu-py/pi-web/releases/latest)

### Windows

1. 下载安装程序：
   - 大多数电脑（x64）：`Pi-Web-windows-x64.exe`
   - 骁龙等 Arm 电脑：`Pi-Web-windows-arm64.exe`
   - 不确定是哪种？打开 **设置 → 系统 → 系统信息**，看「系统类型」写的是 x64 还是 ARM。
2. 双击下载好的 `.exe`，按提示点 **安装**（默认位置即可）。
3. 第一次打开时，Windows 可能提示「Windows 已保护你的电脑」：点 **更多信息** → **仍要运行**。只需要点这一次。
4. 安装完成后浏览器会自动打开 Pi Web 页面。

### Mac

1. 下载安装包：
   - Apple 芯片（M1 及更新）：`Pi-Web-macos-arm64.zip`
   - Intel 芯片：`Pi-Web-macos-x64.zip`
   - 不确定是哪种？打开屏幕左上角 **苹果菜单 → 关于本机**：显示「芯片」的是 Apple 芯片，显示「处理器」的是 Intel。
2. 双击解压，把 **Pi Web** 拖进 **应用程序** 文件夹，然后打开它。
3. 第一次打开会被系统拦下：点 **完成**，然后打开 **系统设置 → 隐私与安全性**，在底部找到 Pi Web 那一行，点 **仍要打开**，再确认一次 **仍要打开**。只需要操作这一次。
4. 浏览器会自动打开 Pi Web 页面。

> 以后每次使用：Windows 从桌面或开始菜单打开 **Pi Web**；Mac 从「应用程序」打开 Pi Web。它会在后台运行，浏览器页面就是工作界面。

---

## 第 3 步：填写 DeepSeek API Key

第一次打开 Pi Web 时，页面会让你选择模型服务：

1. 找到 **DeepSeek**，点击 **API key**。
2. 把第 1 步复制的 `sk-...` 密钥粘贴进去，保存。
3. 回到对话页面，模型选择 **DeepSeek** 即可开始。

如果已经跳过了这一步：点左下角 **设置 → 模型**，找到 DeepSeek 填入 API key 即可。

---

## 第 4 步：复制 Setup Prompt

打开 [SETUP_PROMPT.md](./SETUP_PROMPT.md)，复制里面的全部内容，粘贴到 Pi Web 的对话框里发送。等它执行完成，点击确认即可。

> 说明：安装过程中会包含一个叫 DoubleCheck（对拍）的外部工具，它按照自己官方教程单独安装，不放在本仓库的技能目录中；完整安装要求见 [external-skills/doublecheck/README.md](./external-skills/doublecheck/README.md)。

---

## 常见问题

**Q：Pi Web 页面打不开？**
先确认 Pi Web 正在运行（Windows 在右下角托盘里找 Pi Web 图标，Mac 在顶部菜单栏找 π 图标），然后手动打开浏览器访问 [http://127.0.0.1:30141](http://127.0.0.1:30141)。

**Q：提示「没有可用模型」？**
回到第 3 步，确认 DeepSeek API key 已经填好；也检查 DeepSeek 账户里是否有余额。

**Q：安装或使用中遇到其他问题？**
把报错截图发给我们的联系人即可。
