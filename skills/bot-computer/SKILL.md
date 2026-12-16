---
name: bot-computer
description: Run McCode bot tasks on the host and pair other browser devices with its workspace.
---

# Bot tasks and paired devices

Use **Bots** to open a new agent task or the existing scheduler. Tasks execute on
the McCode host. **Computers & devices** lists named browser sessions paired
with that host. Start pairing on the host, then open its address on the other
computer or phone. Disconnect a named session from the host list.

Open **Bots → Bot computer** to manage the dedicated Linux guest. It has a
persistent virtual disk. Start or shut down the guest, run shell commands in
its workspace, or manage snapshots while it is stopped. In a single-agent
chat with native McCode tools, use the `bot_computer` tool when the user
explicitly requests work on the guest.

Paired devices can use the host's guest through the same panel. The host's
native computer-use tools remain available for tasks explicitly targeting the
host desktop.
