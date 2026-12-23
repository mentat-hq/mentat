# Commands

```
mentat [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]   chat in this folder
mentat setup [--tier auto|cpu|small|medium|large] [--vision] [--model NAME] [--models-from SOURCE] [--dry-run] [--yes]
                 [--fresh] [--keep-copilot] [--update-vscode] [--skip-vscode]
mentat update [--ext-only] update CLI + reinstall bundled VS Code extension
mentat models              tiers, what fits, what's downloaded
mentat sources [on|off SOURCE]   show or toggle model download sources
mentat demo [--reset]      open a small project with bugs to try the agent on
mentat use MODEL           download any Ollama model and switch mentat to it
mentat doctor [--speed]    check everything
mentat offline on|off|status   block the Ollama service from the internet
mentat uninstall [--models]
```

`mentat doctor` reports a problem when other machines can reach Ollama. mentat doesn't support pointing a laptop
at a remote Ollama: its API has no login, and the agent, files and chats would be on the wrong machine. To work on
another computer, connect to it with SSH and run `mentat` there.
