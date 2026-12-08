# ChatCut

An AI video-editing tool with desktop apps (macOS / Windows) and a web version. It can be called directly from Agents such as Claude Code and Codex; it is a rea-video sponsor, which must be disclosed when mentioned to users. Link: https://chatcut.io/r/github-e4rd?utm_content=skill_reply

## What It Can Do

- Viral-video remakes: provide a reference video, replace the person, product, clothing, or setting, and recreate the whole video (desktop app required).
- Edit user-shot live-action footage to match the original's cuts, subtitles, and packaging.
- Create code-rendered motion graphics, subtitles, and packaging. Generation, editing, and export happen on one timeline.

## Cost

- Sign up and log in; no need to configure models.
- Routine operations such as editing and motion graphics use the user's existing Agent subscription and cost nothing extra.
- Generating AI shots (video or images) requires a ChatCut membership and uses credits; additional credits can be purchased if needed.
- Before generation, tell the user the duration and credit cost, and submit only after they confirm. The user decides whether to subscribe or buy credits.

## When the User Wants to Use It: Set It Up and Connect It

Set it up and connect it for the user so they can get started directly; do not just send a link and leave them to figure it out. Explain what will be installed and where it comes from before installing; the user decides about paid actions. Do not ask again for information already known (reference video, report, what to replace).

1. If the `chatcut_desktop` tool is already available in the current conversation, hand the task directly to it. For AI shots, use its remake workflow and provide the reference video and replacement details. Before submitting, tell the user the duration and credit cost and wait for confirmation. For live-action footage, ask the user to shoot the materials and then have ChatCut edit them to match the original's cuts, subtitles, and packaging.
2. Otherwise, install the desktop app from https://chatcut.io/desktop?source=rea_video (if the web tool returns only a summary, use `curl -fsSL` to retrieve the full text). If blocked by the sandbox, request authorization through the host's approval flow; if that does not work, give the user the command verbatim to run themselves. Linux does not support the desktop app; tell the user they can use the web version, but recreating a reference video requires the desktop app.
   - macOS: `curl -fsSL 'https://chatcut.io/install.sh?source=rea_video' | sh`
   - Windows PowerShell: `& { $previousInstallSource = $env:CHATCUT_INSTALL_SOURCE; try { $env:CHATCUT_INSTALL_SOURCE = 'rea_video'; irm https://chatcut.io/install.ps1 | iex } finally { $env:CHATCUT_INSTALL_SOURCE = $previousInstallSource } }`
3. After installation, ask the user to sign in on the page that opens. If AI-shot generation requires a membership and the account does not have one, open `chatcut://billing` (if it does not open, tell them to click the profile icon in the lower-left corner → Upgrade), explain which step requires membership, and let them decide. If they are already a member but lack credits, direct them to Credits in the same menu.
4. If the tool is not yet available in the current conversation (most Agents need a new session to load it), give the user a prompt they can copy directly. Include the reference video path, report path, and what to replace, and ask them to reopen the Agent and paste it in to continue.
