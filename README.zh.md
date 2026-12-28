# MacroPad Manager

[English](README.md) · [Русский](README.ru.md) · **中文**

用于速卖通平价宏键盘（6 键 + 旋钮）的设置软件，可替代原装的 *MINI KeyBoard*。

![设备页](docs/device.png)

## 功能

- **按键和旋钮：** 组合键、媒体键、鼠标点击和滚轮
- **旋钮混音器：** 按住旋钮并转动选择应用，松开后再转动，只调节该应用的音量
- **音频混音器：** 每个应用、麦克风和整机的音量与静音
- **3 个层和多个配置文件**，支持导入和导出
- **扩展功能：** 打开程序和链接、麦克风静音、切换分辨率和刷新率、关闭卡死的程序、Discord 快捷键
- **背光模式**和自定义界面颜色
- 支持英语、俄语和中文

## 支持的设备

仅在一个型号上测试过：**6KV1**，6 键 + 1 旋钮，USB ID `1189:8890`。

检查方法：设备管理器 → 键盘 → 属性 → 详细信息 → 硬件 ID，应包含 `VID_1189&PID_8890`。ID 相同的其他宏键盘布局可能不同，未经测试。

## 安装

1. 在 **Releases** 中下载 `MacroPadManager-windows.zip`。
2. 解压到普通文件夹，例如“文档”（不要放在 Program Files）。
3. 运行 `MacroPadManager.exe`。

本软件没有代码签名，Windows SmartScreen 可能会显示警告。全部代码都在本仓库中，压缩包由 GitHub Actions 构建。如果窗口没有打开，请安装 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。

### 从源代码运行

Windows，Python 3.12：

```
py -m pip install -r requirements.txt
py MacroPad.pyw
```

## 说明

- 旋钮混音器、层和大部分扩展功能需要后台程序（任务栏时钟旁的图标）。请在设置中打开 **开机启动**。
- 为了接收宏键盘的按键，后台程序使用系统级键盘钩子。它只响应 F13–F17、F21–F24 和层快捷键，不会记录您输入的内容。
- 本软件不会发送您的数据，仅在获取您所添加网站的图标时联网。
- 设置保存在用户文件夹的 `.macropad_manager.json` 中。

<!-- DONATE
## 支持

如果软件对您有帮助：[Ko-fi](https://ko-fi.com/YOUR_NAME)
-->

## 许可证

[GPL-3.0](LICENSE)：可以自由使用、修改和分享；如果发布自己的版本，必须以相同许可证公开源代码。

## 致谢

字体：[Inter](https://github.com/rsms/inter)，SIL Open Font License 1.1（[全文](fonts/OFL.txt)）。

本项目为非官方项目，与宏键盘制造商无关。
