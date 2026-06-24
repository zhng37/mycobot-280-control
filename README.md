# myCobot 280 Control

myCobot 280 六轴协作机械臂控制项目，支持三种交互方式。

## 功能

| 控制方式 | 文件 | 说明 |
|---------|------|------|
| 命令行 | `main.py` | 数字菜单选择动作 |
| Web 面板 | `web_server.py` | 浏览器可视化控制 (Flask + WebSocket) |
| 语音控制 | `voice_control.py` | 自然语言语音指令 (阿里云 Qwen ASR + LLM) |

## 硬件要求

- myCobot 280 机械臂
- 麦克风（语音控制模式）

## 安装

```bash
pip install -r requirements.txt
```

> **注意**: `pyaudio` 在 Windows 上可能需要从 [这里](https://www.lfd.uci.edu/~gohlke/pythonlibs/#pyaudio) 下载预编译 wheel。

## 配置

### 机械臂 IP

修改 `robot_actions.py` 中的 IP 地址：

```python
robot = RobotArm(ip="你的机械臂IP", port=9000)
```

### 语音控制 API Key

语音控制使用阿里云 DashScope，需要设置环境变量：

```bash
# Windows
set DASHSCOPE_API_KEY=sk-你的密钥

# Linux / macOS
export DASHSCOPE_API_KEY=sk-你的密钥
```

获取 Key: https://help.aliyun.com/zh/model-studio/get-api-key

## 使用

### 命令行控制台

```bash
python main.py
```

按键选择动作，0 退出。

### Web 控制面板

```bash
python web_server.py
```

浏览器打开 `http://localhost:5000`，支持：
- 基础动作（归零、待机、观测）
- 表演动作（点头、摇头、扫描旋转）
- 单关节角度控制
- 关节摇摆
- 实时角度显示

### 语音控制

```bash
python voice_control.py
```

用自然语言说出指令，例如：
- 「回原点」
- 「把大臂抬到 45 度」
- 「左右扫描看看」
- 「来，点个头」
- 「退出吧不玩了」

## 可用动作

| 动作 | 说明 |
|------|------|
| 归零复位 | 所有关节回到 0° |
| 待机姿态 | 折叠收起 |
| 观测姿态 | 直立前倾 |
| 扫描旋转 | 底座左右扫描 |
| 关节摇摆 | 指定关节摇摆 |
| 点头 | 关节 4 点头 |
| 摇头 | 关节 5 摇头 |
| 单关节控制 | 单独控制某个关节角度 |

## 项目结构

```
├── main.py              # 命令行控制台
├── web_server.py        # Web 控制服务器
├── voice_control.py     # 语音控制（ASR + LLM）
├── robot_actions.py     # 机械臂动作封装
├── templates/
│   └── index.html       # Web 控制面板前端
└── requirements.txt     # Python 依赖
```

## License

MIT
