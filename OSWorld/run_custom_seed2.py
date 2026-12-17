"""Run an arbitrary desktop task with Doubao Seed 2 and save its trajectory."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

from desktop_env.desktop_env import DesktopEnv
from mm_agents.doubao_seed2_agent import DoubaoSeed2Agent


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        default='Open the text editor and type "hello world".',
        help="Arbitrary desktop task for the agent",
    )
    parser.add_argument("--model", default="doubao-seed-2-0-lite-260428")
    parser.add_argument("--provider", default="docker")
    parser.add_argument("--max-steps", type=int, default=15)
    parser.add_argument("--pause", type=float, default=2.0)
    parser.add_argument("--history-n", type=int, default=5)
    parser.add_argument("--reasoning-effort", choices=["minimal", "low", "medium", "high"], default="high")
    parser.add_argument("--headless", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--output-dir", default="custom_runs")
    return parser.parse_args()


def write_jsonl(path: Path, item: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")


def main() -> int:
    args = arguments()
    if not os.environ.get("ARK_API_KEY"):
        raise SystemExit("请先设置 ARK_API_KEY；不要把密钥写进代码或提交到 Git。")

    timestamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.output_dir) / timestamp
    run_dir.mkdir(parents=True, exist_ok=False)
    trajectory_path = run_dir / "trajectory.jsonl"
    metadata = {
        "task": args.task,
        "model": args.model,
        "provider": args.provider,
        "started_at": dt.datetime.now().isoformat(),
    }
    (run_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    task_config = {
        "id": f"custom-seed2-{timestamp}",
        "instruction": args.task,
        "config": [],
        "evaluator": {"func": "infeasible"},
    }
    agent = DoubaoSeed2Agent(
        model=args.model,
        history_n=args.history_n,
        reasoning_effort=args.reasoning_effort,
    )
    env = DesktopEnv(
        provider_name=args.provider,
        os_type="Ubuntu",
        action_space="pyautogui",
        headless=args.headless,
    )
    recording_started = False
    completed = False
    failure_message = None

    try:
        print(f"运行目录: {run_dir.resolve()}")
        print(f"任务: {args.task}")
        observation = env.reset(task_config=task_config)
        agent.reset()
        (run_dir / "step_000_before.png").write_bytes(observation["screenshot"])
        env.controller.start_recording()
        recording_started = True

        for model_step in range(1, args.max_steps + 1):
            print(f"\n===== 模型步骤 {model_step}/{args.max_steps} =====")
            reply = agent.predict(args.task, observation["screenshot"])
            print("Thinking:")
            print(reply.reasoning or "（模型未返回思考摘要）")
            print("Action output:")
            print(reply.content or "（空）")

            if not reply.executable_actions:
                completed = True
                write_jsonl(
                    trajectory_path,
                    {
                        "model_step": model_step,
                        "status": "completed",
                        "reasoning": reply.reasoning,
                        "content": reply.content,
                        "usage": reply.usage,
                    },
                )
                print("模型未返回动作块，按官方协议视为任务结束。")
                break

            for action_index, (parsed, executable) in enumerate(
                zip(reply.actions, reply.executable_actions), start=1
            ):
                print(f"执行动作 {action_index}: {parsed}")
                observation, reward, done, info = env.step(executable, args.pause)
                screenshot_name = f"step_{model_step:03d}_{action_index:02d}_after.png"
                (run_dir / screenshot_name).write_bytes(observation["screenshot"])
                write_jsonl(
                    trajectory_path,
                    {
                        "model_step": model_step,
                        "action_index": action_index,
                        "reasoning": reply.reasoning,
                        "content": reply.content,
                        "parsed_action": parsed,
                        "executable_action": executable,
                        "reward": reward,
                        "done": done,
                        "info": info,
                        "screenshot": screenshot_name,
                        "usage": reply.usage,
                    },
                )
                if info.get("action_execution_failed"):
                    details = info.get("action_execution", {})
                    raise RuntimeError(
                        "GUI 动作在虚拟机中执行失败："
                        f"returncode={details.get('returncode')}, "
                        f"error={details.get('error') or 'unknown error'}"
                    )
                if done:
                    completed = True
                    break
            if completed:
                break
    except KeyboardInterrupt:
        print("\n收到中断，正在保存已有 trajectory。")
        failure_message = "Interrupted by user"
    except Exception as error:
        failure_message = str(error)
        print(f"\n运行失败，正在保存已有 trajectory：{failure_message}")
    finally:
        if recording_started:
            try:
                env.controller.end_recording(str((run_dir / "recording.mp4").resolve()))
            except Exception as error:
                print(f"录屏保存失败，但截图和 trajectory 仍然保留: {error}")
        env.close()

    metadata["finished_at"] = dt.datetime.now().isoformat()
    metadata["completed"] = completed
    if failure_message:
        metadata["error"] = failure_message
    (run_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n完成。结果保存在: {run_dir.resolve()}")
    return 1 if failure_message else 0


if __name__ == "__main__":
    raise SystemExit(main())
