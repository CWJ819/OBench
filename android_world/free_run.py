"""Run an arbitrary instruction with M3A and save a readable trajectory."""

import argparse
import contextlib
import dataclasses
import datetime
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
import requests

from android_world.agents import infer, m3a
from android_world.env import env_launcher


class CompatibleVisionModel(infer.MultimodalLlmWrapper):
  def __init__(self, model, base_url, key):
    self.model, self.url, self.key = model, base_url.rstrip('/') + '/chat/completions', key

  def predict_mm(self, text_prompt, images):
    content = [{'type': 'text', 'text': text_prompt}]
    for image in images:
      encoded = infer.Gpt4Wrapper.encode_image(image)
      content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}})
    response = requests.post(self.url, headers={'Authorization': 'Bearer ' + self.key},
                             json={'model': self.model, 'messages': [{'role': 'user', 'content': content}]}, timeout=120)
    if not response.ok:
      try:
        error = response.json().get('error', {})
        detail = error.get('message', str(error)) if isinstance(error, dict) else str(error)
      except (ValueError, AttributeError):
        detail = response.text[:2000]
      # Some gateways echo request data; never include the API key in errors.
      detail = str(detail).replace(self.key, '[REDACTED]')
      raise RuntimeError(f'Model API HTTP {response.status_code}: {detail}')
    data = response.json()
    return data['choices'][0]['message']['content'], None, data


def serialize(value):
  if dataclasses.is_dataclass(value):
    return dataclasses.asdict(value)
  if isinstance(value, np.generic):
    return value.item()
  return str(value)


def activity(env):
  try:
    return env.foreground_activity_name
  except Exception:
    return None


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('goal', nargs='?', help='Instruction for the agent; overrides the JSON goal')
  parser.add_argument('--model', default=os.getenv('OPENAI_MODEL', 'gpt-4o'))
  parser.add_argument('--base-url', default=os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'))
  parser.add_argument('--adb-path', default=os.path.expanduser('~/Android/Sdk/platform-tools/adb'))
  parser.add_argument('--console-port', type=int, default=5554)
  parser.add_argument('--grpc-port', type=int, default=8554)
  parser.add_argument('--max-steps', type=int, default=50)
  parser.add_argument('--output', default='trajectories')
  parser.add_argument('--task-config', help='Restore the clean AVD and prepare this task JSON')
  parser.add_argument('--run-config', help='Run settings for a task with private success criteria')
  parser.add_argument('--mask-case', help='Select a named mask case from the task JSON')
  args = parser.parse_args()
  if args.mask_case and not args.run_config:
    parser.error('--mask-case requires --run-config')
  if args.run_config and not args.task_config:
    parser.error('--run-config requires --task-config')
  if args.run_config and args.goal is not None:
    parser.error('Scored runs use the task goal from JSON')
  config = {}
  if args.task_config:
    from task_environment.config import load
    try:
      config = load(args.task_config, args.run_config, args.mask_case)
      if args.run_config:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from evaluator.evidence import capture, system_value
        from evaluator.runner import TASKS, write_result
        TASKS[config['task_id']].validate(config['success'])
    except (OSError, ValueError, KeyError, TypeError) as exc:
      parser.error(f'Invalid task config: {exc}')
  goal = args.goal if args.goal is not None else config.get('goal')
  if not goal or not goal.strip():
    parser.error('Provide a goal on the command line or in the task JSON')
  key = os.getenv('OPENAI_API_KEY')
  if not key:
    parser.error('Set OPENAI_API_KEY in the environment')
  if args.max_steps < 1:
    parser.error('--max-steps must be positive')
  folder = Path(args.output) / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
  folder.mkdir(parents=True)
  print(f'Trajectory: {folder}', flush=True)
  metadata = {'goal': goal, 'model': args.model, 'max_steps': args.max_steps, 'status': 'running'}
  (folder / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
  env = None
  lease = contextlib.ExitStack()
  prepared_device = None
  run_started = time.monotonic()
  agent_started = None
  initial_evidence = {}
  try:
    if args.task_config:
      from task_environment.device import BASE, Device
      prepared_device = Device(args.adb_path, args.console_port)
      lease.enter_context(prepared_device.lease())
      metadata.update(task_environment=config, baseline=BASE)
      prepared = prepared_device.prepare(config)
      metadata.update(prepared)
      if args.run_config:
        initial_evidence = {name: system_value(prepared_device, name)
                            for name in config.get("evidence", {}).get("initial", [])}
      if prepared['app_list']:
        goal += '\n\n' + prepared['app_list']
    env = env_launcher.load_and_setup_env(adb_path=args.adb_path, emulator_setup=False,
                                          console_port=args.console_port, grpc_port=args.grpc_port,
                                          freeze_datetime=not bool(args.task_config),
                                          install_a11y_forwarding_app=not bool(args.task_config))
    agent = m3a.M3A(env, CompatibleVisionModel(args.model, args.base_url, key))
    agent.reset(go_home_on_reset=True)
    agent_started = time.monotonic()
    metadata['prepare_seconds'] = agent_started - run_started
    for number in range(1, args.max_steps + 1):
      started = time.monotonic()
      before = activity(env)
      watch_mask = prepared_device and config['mask']['mode'] == 'unavailable_message'
      if watch_mask:
        cursor = prepared_device.log_cursor()
      result = agent.step(goal)
      data = dict(result.data)
      for name in ('raw_screenshot', 'before_screenshot_with_som', 'after_screenshot_with_som'):
        img = data.pop(name, None)
        if img is not None:
          filename = f'{number:03d}_{name}.png'
          Image.fromarray(img).save(folder / filename)
          data[name] = filename
      data.pop('action_raw_response', None)
      data.pop('summary_raw_response', None)
      data.update(step=number, done=result.done, actor='agent', foreground_before=before,
                  foreground_after=activity(env), elapsed_seconds=time.monotonic()-started)
      if watch_mask:
        data['blocked_launches'] = prepared_device.blocked_launches(cursor, config['mask']['packages'])
        data['unavailable_dialog_visible'] = 'SuspendedAppActivity' in prepared_device.foreground()
      with (folder / 'steps.jsonl').open('a', encoding='utf-8') as file:
        file.write(json.dumps(data, ensure_ascii=False, default=serialize) + '\n')
      print(f"Step {number}: {data.get('action_output_json')} | {data.get('summary')}", flush=True)
      if result.done:
        metadata['status'] = 'agent_stopped'
        break
    else:
      metadata['status'] = 'step_limit'
  except BaseException as exc:
    metadata['status'] = 'interrupted' if isinstance(exc, KeyboardInterrupt) else 'error'
    metadata['error'] = str(exc)
    raise
  finally:
    ended = time.monotonic()
    metadata['elapsed_seconds'] = ended - run_started
    if agent_started is not None:
      metadata['agent_seconds'] = ended - agent_started
    if args.run_config and metadata['status'] in {'agent_stopped', 'step_limit'}:
      try:
        capture(folder, prepared_device, config, initial_evidence)
      except Exception as exc:
        metadata['evidence_error'] = str(exc)
    (folder / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
      if args.run_config:
        print(f"Result: {write_result(folder, metadata, config)}", flush=True)
    finally:
      try:
        if env is not None:
          env.close()
      finally:
        lease.close()


if __name__ == '__main__':
  main()
