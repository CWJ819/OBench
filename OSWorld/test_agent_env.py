
from desktop_env.desktop_env import DesktopEnv
from pathlib import Path
import time

# 使用 quickstart.py 中已经验证成功的配置
example = {
    "id": "94d95f96-9699-4208-98ba-3c3119edf9c2",
    "instruction": "I want to install Spotify on my current system. Could you please help me?",
    "config": [
        {
            "type": "execute",
            "parameters": {
                "command": [
                    "python",
                    "-c",
                    "import pyautogui; import time; pyautogui.click(960, 540); time.sleep(0.5);"
                ]
            }
        }
    ],
    "evaluator": {
        "func": "check_include_exclude",
        "result": {
            "type": "vm_command_line",
            "command": "which spotify"
        },
        "expected": {
            "type": "rule",
            "rules": {
                "include": ["spotify"],
                "exclude": ["not found"]
            }
        }
    }
}

output_dir = Path("test_output")
output_dir.mkdir(exist_ok=True)

env = DesktopEnv(
    provider_name="docker",
    os_type="Ubuntu",
    action_space="pyautogui",
    headless=True
)

try:
    print("Starting OSWorld environment...")
    obs = env.reset(task_config=example)
    print("Environment ready!")

    # 第一次截图
    print("Observation keys:", list(obs.keys()))
    screenshot = obs["screenshot"]

    (output_dir / "before.png").write_bytes(screenshot)
    print("Saved before.png")

    # 执行 GUI 操作
    print("Executing mouse right-click...")
    obs, reward, done, info = env.step(
        "pyautogui.rightClick()"
    )

    time.sleep(2)

    # 第二次截图
    screenshot = obs["screenshot"]

    (output_dir / "after.png").write_bytes(screenshot)
    print("Saved after.png")

    print("Reward:", reward)
    print("Done:", done)

finally:
    env.close()
    print("Environment closed.")

