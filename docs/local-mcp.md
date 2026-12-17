# Local QA with Codex or Claude Code

Use the model in your current client to test an Android device or iOS Simulator and open a local report. The client launches a Python MCP server over stdio. The browser displays results, while the agent controls the device through six MCP tools. This path needs no GitHub runner, GitHub secrets, quota probe or additional model API key. Your client's normal authentication, network use and usage limits still apply.

## Install once

From this repository on macOS or Linux, with Python 3.10+, venv and a signed-in CLI on PATH, run one of the following.

```bash
./local.sh setup codex
# or
./local.sh setup claude
# or, with both CLIs installed
./local.sh setup both
```

This creates `.venv-local`, installs [the local dependencies](../requirements-local.txt), registers the user-level server `mobile-qa` with absolute paths and prints diagnostics. Restart the client in a trusted project. Check with `codex mcp get mobile-qa` or `claude mcp get mobile-qa`. For manual configuration, run `./local.sh setup` without a client and register the absolute path to `.venv-local/bin/python` with arguments `/absolute/path/to/scripts/local.py`, `mcp` and optionally `--no-browser`.

- **Android** — Start an emulator or connect an unlocked test phone with USB debugging authorized. Check `adb devices`. Supply the installed package or the absolute path to one APK. SDK Build Tools (`aapt2`) or `apkanalyzer` can detect its package. Without them, pass the correct package too. Installation uses `adb install -r` and can update an existing installation. Split APK sets and AABs require a separate install.
- **iOS** — On macOS, install Xcode and AXe (`brew install cameroncooke/axe/axe`), then boot an iOS Simulator. Supply a Simulator build directory ending in `.app` or an installed bundle ID. Physical iPhones and App Store IPA files are outside this path.
- **Check** — Run `./local.sh doctor` to see available device IDs and [personas](../personas.json). Only the chosen platform needs to be ready. If multiple devices are online, specify the exact ID. A single process tests one device and persona at a time. Processes sharing this checkout lock a device while testing.

## Ask the client

> Use mobile-qa to test /Users/me/Builds/app-debug.apk on Android with persona malik. Read my PRD.md and pass the acceptance criteria for onboarding as the mission. Test invalid input, back navigation, retries and layout. Record each confirmed issue with screenshots. Finish with the coverage, gaps and private report link. Use test data only.

For an installed app, replace the path with an app ID such as `com.example.demo`. For iOS, use a path like `/Users/me/Builds/Debug-iphonesimulator/Demo.app` and persona `clara`. The client reads your PRD with its own permissions. Only the mission text is passed to the server.

1. `qa_devices` lists tools, devices and personas. `qa_start` accepts platform, app_id or build, optional device_id, persona and mission. The default personas are anna and clara. It launches the app, returns a run ID with the first screenshot and opens the live report.
2. `qa_step` takes the run ID and one of screen, tap, long-press, swipe, back, enter, type or open. Each action returns a screenshot and visible elements. Android coordinates use real pixels (double the PNG coordinates). iOS uses points. Android replacement typing strips non-ASCII characters. Check the resulting screenshot.
3. `qa_issue` saves severity, reproduction steps, actual and expected results and numbered evidence. `qa_finish` writes the final report with a score or an abort reason, then releases the device. Android also builds the ECR trace and enables **Open app map** on the report. Review omitted actions and the initial device state before replay.
4. `qa_report` reopens a saved local run. The server serves one report at a time. Starting another test or closing the client ends the previous link. Keep the following command running to view results independently.

```bash
./local.sh report                          # latest, opens the browser
./local.sh report <run-id> --port 8765 --no-browser  # prints a private link
```

The web server binds to 127.0.0.1 on a free port by default. Keep the tokenized URL private. Reports live under `runs/<run-id>/` with `local.json`, `SUMMARY.md` and `<platform>/results/<persona>/` containing numbered screenshots, `report.md` and `findings.json`. The live JSON and screenshots persist even if the client disconnects before finishing. Use a new run to resume testing. The Android [dashboard](dashboard.md) also opens completed local traces using `python3 scripts/dashboard.py runs/<run-id>`.

## Boundaries and troubleshooting

- Use a dedicated test device and test accounts. Local mode leaves OS settings and app data in place. Personas guide behavior only. There is no automatic network blocking, device reset, production account protection or OS crash-log collection. Never approve real purchases or destructive actions. The client receives screenshots, UI text and tool results, which may be sent to its model provider. Local results, XML, typed values and trace parameters are **unencrypted** and git-ignored. Delete the relevant run directory when done.
- For a slow build install, install it first and use the app ID. If a tool times out, check `qa_report` and capture with `qa_step` action `screen` before repeating a gesture. For Codex, you can increase `tool_timeout_sec` in the existing `[mcp_servers.mobile-qa]` section. If the browser does not open, use the complete returned URL, including the fragment.
- If you move the checkout, remove the old registration with `codex mcp remove mobile-qa` or `claude mcp remove mobile-qa -s user`, then rerun setup.
- Offline checks after setup use `.venv-local/bin/python -m unittest discover -s tests -p 'test_local_qa.py' -v`. Device commands are simulated. The integration test starts a real stdio server and connects with an MCP client.

[Codex MCP configuration](https://developers.openai.com/codex/mcp/) · [Claude Code MCP configuration](https://code.claude.com/docs/en/mcp) · [Vietnamese instructions](../i18n/vi/docs/local-mcp.md)
