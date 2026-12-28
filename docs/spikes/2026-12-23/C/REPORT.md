# Spike C Report — SREGym Feasibility on Local Kind Cluster

## Setup & Environment
- **SREGym Repo**: Cloned outside project repo at `~/sregym-spike/SREGym` in WSL2 (`Ubuntu-24.04`), commit `fc8e693970fd8ee8a564e249f2fa195489bc54b0`, **MIT License** (`LICENSE.txt`).
- **WSL2 Host**: Kernel `6.18.33.2-microsoft-standard-WSL2`, `20` CPUs, `15704 MiB` RAM (`4096 MiB` swap), Python `3.12.3`, Docker `29.10.2`, `uv 0.14.0`, `kubectl`, `helm v4.0.0`, `kind v0.27.0` ([wsl_env.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/C/evidence/wsl_env.txt)).
- **Pre-setup Fixes**: Added WSL user to `docker` group (for `/var/run/docker.sock`) and raised `fs.inotify.max_user_instances=1024`, `fs.inotify.max_user_watches=1048576` per `kind/README.md:14-18`.

## Runs
- **Cluster Creation** ([kind_setup.log](file:///e:/AI-SRE/docs/spikes/2026-12-23/C/evidence/kind_setup.log)): `bash kind/setup_kind_cluster.sh` created all 4 nodes (`kind-control-plane`, `kind-worker`, `kind-worker2`, `kind-worker3` `Ready`), then **timed out after 900s** waiting for Calico (`calico/node:v3.29.3` image pull took `8m49s`; `calico-node` pods reached `1/1 Running` shortly after, `calico-kube-controllers` remained `ContainerCreating`).
- **Idle Cluster Memory** ([idle_docker_stats.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/C/evidence/idle_docker_stats.txt)): `2425 MiB` used / `13279 MiB` available (`kind-control-plane` `780.6 MiB`, workers `325–485 MiB` each).
- **Run 1 (`namespace_memory_limit` with `stratus` + `openai/qwen3:4b-q4_K_M`)**: **Blocked at `--check-setup`** ([check_setup_pass.log](file:///e:/AI-SRE/docs/spikes/2026-12-23/C/evidence/check_setup_pass.log)). Even with Windows Ollama listening on `0.0.0.0:11434`, WSL2 -> `172.19.176.1:11434` timed out (Windows Firewall), and WSL2 Docker containers -> `host.docker.internal:11434` hit `172.17.0.1` (`Connection refused`, because Docker Engine runs inside WSL2). Cleaned up with `kind delete cluster --name kind`.

## Questions Q1–Q7
- **Q1 (Cluster & RAM)**: 4-node kind cluster used `2425 MiB` RAM at idle out of `15704 MiB` WSL2 RAM (`13279 MiB` free), so idle RAM fits, but Calico setup exceeded the 900s script timeout and no problem could be run.
- **Q2 (17 SREGym-Lite problems on kind)**: All 17 problems listed in `docs/SREGym-Lite.md:45-62` are registered in `sregym/conductor/problems/registry.py` (`17/17` verified) and explicitly curated for kind (`docs/SREGym-Lite.md:5-8`), excluding TrainTicket and hardware faults.
- **Q3 (Agent interface & effort)**: Registered in `agents.yaml` (`name`, `kickoff_command`, `kickoff_env`, `container_isolation`) with a driver in `clients/<agent>/`. Launches as an isolated Docker container by default (`container_isolation=true`, or host process if `false`). Exposes 5 MCP servers (`mcp_server/sregym_mcp_server.py:36-40`): `/kubectl`, `/jaeger`, `/loki`, `/prometheus`, `/submit`. Estimated adapter effort: **~2–3 days** (registering in `agents.yaml`, wiring MCP client calls to our investigator/executor, and handling `AGENT_API_BASE`).
- **Q4 (Git / deploy events)**: **Not exposed.** `mcp_server/sregym_mcp_server.py` has no git log, git diff, or deploy event tools (`rollback_tool.py:214-280` only diffs K8s YAML). Of the 17 Lite problems, 10 involve K8s/app config or rollout changes mappable to change events (`env_variable_shadowing_astronomy_shop`, `mutating_webhook_resource_limits_social_network`, `namespace_memory_limit`, `secret_rotation_stale_env_credentials_astronomy_shop`, `unschedulable_incorrect_port_assignment`, `duplicate_pvc_mounts_social_network`, `rolling_update_misconfigured_social_network`, `service_wrong_pod_selection_hotel_reservation`, `network_policy_block`, `internal_traffic_policy_local_astronomy_shop`).
- **Q5 (Models & Judge)**: `README.md:319-382` and `main.py:267-298` use LiteLLM for both agent and judge (`JUDGE_API_BASE` defaults to `AGENT_API_BASE`), so a paid API is **not** required by SREGym's code — local OpenAI-compatible `/v1` endpoints work in principle, but **failed in our WSL2 + Windows Ollama topology** due to Windows Firewall / `host.docker.internal` routing.
- **Q6 (Reproducibility)**: `main.py` supports `--n-attempts` (`main.py:323, 1365`) for repeats (e.g. 5 repeats) and `--resume` (`main.py:430`), writing per-problem/agent CSVs (`main.py:166`) and phase ledgers (`main.py:786`), **but has no `--seed` flag** (`main.py` CLI parser).
- **Q7 (Failure modes)**: (1) WSL2 `docker.sock` permission denied (~2m); (2) `calico/node` pull + startup >900s timeout (~21m); (3) WSL2 -> Windows Ollama blocked by Windows Firewall + Docker `host.docker.internal` resolving to `172.17.0.1` (~5m).

## Go / No-Go Decision: **NO-GO**
Applying the literal rule: no problem completed end-to-end with grading in the time box, and Calico cluster setup timed out at 900s.

## Fallback: AIOpsLab (`microsoft/AIOpsLab`, `576c3f080c7ae2459a972afd4a2f8d5f01828430`)
- **Q1**: Uses `kind` (`kind/kind-config-x86.yaml`, `kind/kind-config-arm.yaml`).
- **Q3**: Agents register in `clients/registry.py` and run in-process, receiving `aiopslab/observer/` (`log_api.py`, `metric_api.py`, `trace_api.py`) + orchestrator actions (`kubectl`, `exec_shell`).
- **Q4**: Does **not** expose git/deploy events (`aiopslab/orchestrator/actions/base.py:222-275` has GitHub commit fetching commented out).
- **Q5**: Agent supports local OpenAI-compatible endpoints (`clients/vllm.py`, `clients/qwen.py`, `clients/generic_openai.py`), but `LLMJudge` (`aiopslab/orchestrator/evaluators/qualitative.py:66-77`) hardcodes `OpenAI(api_key=os.getenv("OPENAI_KEY"))`.
