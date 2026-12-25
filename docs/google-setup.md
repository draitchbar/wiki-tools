# Google setup: Gmail, Drive, Calendar and Tasks

How to let a wiki read your Google account through Google's own servers, in Copilot CLI and Claude Code, step by step: first a sign-in client in Google Cloud (step 1), then the servers in each client you use (step 2 for Copilot CLI, step 3 for Claude Code).

**TL;DR**
- Create one sign-in client in Google Cloud per Google account (step 1), then add the servers and sign in, once in each client on each computer (step 2 for Copilot CLI, step 3 for Claude Code).
- Copilot CLI needs these servers for all four services. In Claude Code, use them for Tasks and preferably Drive; the claude.ai connectors serve Gmail and Calendar.
- These servers' access is read-only: decline a Google sign-in page that asks for more. The claude.ai connectors can write: block their write tools (end of step 3).
- Never put the client secret in a wiki, a repository or a chat.
- An error, or a sign-in that doesn't last: "If it fails".

**Do you need this?**

| You use | Gmail | Drive | Calendar | Tasks |
|---|---|---|---|---|
| Copilot CLI | yes | yes | yes | yes |
| Claude Code | no: connect Gmail in claude.ai (Settings → Connectors), which can also download attachments | recommended; the claude.ai connector works too | no, the claude.ai connector works (block its write tools, last list below) | yes |

You do step 1 once per Google account, and step 2 or 3 once in each client on each computer. Add only the servers you need; you can add more later (step 4). All access is **read-only**.

The servers' names (`google_gmail`, `google_drive`, `google_calendar`, `google_tasks`) must stay as they are: the wiki knows them by these names.

## 1. Google Cloud: create your project and sign-in client
Google asks for a small project of your own, so that the sign-in belongs to you. One page does it all:

1. Open **[Google's setup page for personal use](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true)**, signed in with the Google account the wiki should read.
2. Under **Select Project**, choose **Create a new project**.
3. Give the client a **name**, such as `wiki`.
4. Check that **Application type** is **Desktop app** and that **Use this client for an AI-powered agent** is selected.
5. Agree to Google's user data policy and click **Continue**. Google now switches on the services (each one's API and its MCP service) and creates the client.
6. Copy the **Client ID** and the **Client Secret** to your password manager. Never put the secret in a wiki, a repository or a chat.

This is Google's "Personal mode": the client works only for your own account, and needs no approval from Google. Source: [Google's guide](https://developers.google.com/workspace/guides/configure-mcp-servers), "Quick setup for personal use". If a service is missing later (an HTTP 403 after a good sign-in), switch it on in the same project with its link under "If it fails".

## 2. Copilot CLI
1. **Open the file** `~/.copilot/mcp-config.json` (on Windows `C:\Users\<you>\.copilot\mcp-config.json`). Create it if it isn't there.
2. **Paste the servers you need** from the block below, and put your client ID in each. If the file already has servers, add only the entries, beside the others inside `"mcpServers"`, and keep it valid JSON (no comma after the last entry).
   ```json
   {
     "mcpServers": {
       "google_gmail": {
         "type": "http", "url": "https://gmailmcp.googleapis.com/mcp/v1",
         "oauthClientId": "<client id>", "oauthPublicClient": false,
         "oauthScopes": ["https://www.googleapis.com/auth/gmail.readonly"],
         "auth": {"redirectPort": 53683},
         "tools": ["search_threads", "get_thread", "get_message", "list_labels"]
       },
       "google_drive": {
         "type": "http", "url": "https://drivemcp.googleapis.com/mcp/v1",
         "oauthClientId": "<client id>", "oauthPublicClient": false,
         "oauthScopes": ["https://www.googleapis.com/auth/drive.readonly"],
         "auth": {"redirectPort": 53683},
         "tools": ["search_files", "get_file_metadata", "read_file_content", "download_file_content", "list_file_revisions"]
       },
       "google_calendar": {
         "type": "http", "url": "https://calendarmcp.googleapis.com/mcp/v1",
         "oauthClientId": "<client id>", "oauthPublicClient": false,
         "oauthScopes": ["https://www.googleapis.com/auth/calendar.calendarlist.readonly", "https://www.googleapis.com/auth/calendar.events.readonly"],
         "auth": {"redirectPort": 53683},
         "tools": ["list_calendars", "list_events", "get_event"]
       },
       "google_tasks": {
         "type": "http", "url": "https://tasksmcp.googleapis.com/mcp/v1",
         "oauthClientId": "<client id>", "oauthPublicClient": false,
         "oauthScopes": ["https://www.googleapis.com/auth/tasks.readonly"],
         "auth": {"redirectPort": 53683},
         "tools": ["list_task_lists", "list_tasks", "get_task"]
       }
     }
   }
   ```
   `tools` lists what Copilot may use, so it never sees the tools that send, change or delete. Keep `/mcp/v1` in the addresses: `/mcp/v1self` leaves results out without saying so.

   **Copilot can draft the entries, but you paste them.** In a wiki, the guard refuses any agent's change to `mcp-config.json`, and any shell command naming it (Copilot CLI's own files, [`docs/guard.md`](guard.md)). In the wiki, ask for example: *"Read ~/.copilot/mcp-config.json with your view tool and draft the google_drive entry from https://github.com/draitchbar/wiki-tools/blob/main/docs/google-setup.md, with the client ID of the google_gmail entry, for me to paste."* The file holds no client secret, and the secret never goes in a chat.
3. **Start `copilot`** (again, if it was running: it reads the file at start).
4. **Sign in to each server** by its name. The first try always fails, because Copilot asks for the client secret only afterwards:
   1. Type `/mcp auth google_gmail` (or `google_drive`, `google_calendar`, `google_tasks`).
   2. Your browser opens. Sign in, and check that Google asks only for **read** access (see "Read-only" below).
   3. Copilot says **Authentication failed**. On that screen press `e`, enter the client secret, and sign in once more.
5. **Check each server.** Start `copilot` in a wiki and ask one of these; choose "Yes, and don't ask again" when Copilot asks about the read tool (never for a write tool):
   ```text
   Use google_gmail to list my Gmail labels. Answer here only.
   Use google_drive to show the metadata of one file I name: <a file name>. Answer here only.
   Use google_calendar to list my calendars. Answer here only.
   Use google_tasks to list my task lists. Answer here only.
   ```
   You should get your labels, the file, your calendars or your task lists. If not, see "If it fails".

## 3. Claude Code
1. **Add each server** you need: put your client ID in its command and run it in a terminal (on Windows in Git Bash). Each asks for the client secret.
   ```
   claude mcp add-json --scope user google_gmail '{"type":"http","url":"https://gmailmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/gmail.readonly"}}' --client-secret
   claude mcp add-json --scope user google_drive '{"type":"http","url":"https://drivemcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/drive.readonly"}}' --client-secret
   claude mcp add-json --scope user google_calendar '{"type":"http","url":"https://calendarmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/calendar.calendarlist.readonly https://www.googleapis.com/auth/calendar.events.readonly"}}' --client-secret
   claude mcp add-json --scope user google_tasks '{"type":"http","url":"https://tasksmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/tasks.readonly"}}' --client-secret
   ```
2. **Sign in to each server.** Start `claude`, type `/mcp`, choose the server and sign in. Check that Google asks only for **read** access.
3. **Block the write tools.** Claude Code lists each server's tools for sending, changing and deleting too. Google refuses them with a read-only sign-in; deny rules keep them out of the session as well. For a service you use as a wiki source, `/wiki:bind-reader` gives you the lines, so skip it. Otherwise add the service's list below to `permissions.deny` in the **wiki's own** `.claude/settings.json`, keeping the file valid JSON (no comma after the last item): with a broken file, Claude Code ignores all of it, denies included.
4. **Check each server.** Start `claude` in a wiki and ask the same questions as in step 2.5.

**Write tools to block in Claude Code.**

Gmail:
```json
"mcp__google_gmail__create_draft",
"mcp__google_gmail__update_draft",
"mcp__google_gmail__send_message",
"mcp__google_gmail__reply",
"mcp__google_gmail__forward",
"mcp__google_gmail__label_thread",
"mcp__google_gmail__unlabel_thread",
"mcp__google_gmail__apply_sensitive_thread_label",
"mcp__google_gmail__trash_thread",
"mcp__google_gmail__untrash_thread",
"mcp__google_gmail__mark_thread_spam",
"mcp__google_gmail__unmark_thread_spam",
"mcp__google_gmail__label_message",
"mcp__google_gmail__update_message_labels",
"mcp__google_gmail__unlabel_message",
"mcp__google_gmail__apply_sensitive_message_label",
"mcp__google_gmail__trash_message",
"mcp__google_gmail__untrash_message",
"mcp__google_gmail__mark_message_spam",
"mcp__google_gmail__unmark_message_spam",
"mcp__google_gmail__create_label",
"mcp__google_gmail__create_filter",
"mcp__google_gmail__update_label"
```
Drive:
```json
"mcp__google_drive__add_comment_reply",
"mcp__google_drive__copy_file",
"mcp__google_drive__create_file",
"mcp__google_drive__request_access",
"mcp__google_drive__resolve_comment_thread",
"mcp__google_drive__share_file",
"mcp__google_drive__trash_file",
"mcp__google_drive__update_file",
"mcp__google_drive__upload_file_revision"
```
Calendar:
```json
"mcp__google_calendar__create_event",
"mcp__google_calendar__update_event",
"mcp__google_calendar__delete_event",
"mcp__google_calendar__respond_to_event"
```
Tasks:
```json
"mcp__google_tasks__create_task",
"mcp__google_tasks__update_task",
"mcp__google_tasks__delete_task",
"mcp__google_tasks__undelete_task",
"mcp__google_tasks__move_task",
"mcp__google_tasks__complete_task",
"mcp__google_tasks__uncomplete_task",
"mcp__google_tasks__create_task_list",
"mcp__google_tasks__update_task_list"
```
The claude.ai connectors can write too, and their sign-in allows it. `/wiki:bind-reader` gives you the lines for Gmail's and Drive's connectors. For Calendar's:
```json
"mcp__claude_ai_Google_Calendar__create_event",
"mcp__claude_ai_Google_Calendar__update_event",
"mcp__claude_ai_Google_Calendar__delete_event",
"mcp__claude_ai_Google_Calendar__respond_to_event"
```

## 4. Adding a server later
When one server already works (say, `google_gmail`), skip step 1: the same client works for every service. Add the new server as in step 2 or 3 with the same client ID, start the client again so it loads the server, and sign in by the new name. An HTTP 403 then means the service isn't switched on in that project (its link under "If it fails").

## 5. Use it in a wiki
- **As a source**, read into the wiki's pages: `/wiki:add-source gmail` (or `google-drive`), then `/wiki:bind-reader <key>`. A wiki that already has the source needs only `/wiki:bind-reader <key>`. In Claude Code it suggests the claude.ai connector for Gmail; choose `google_gmail` if you don't need attachments. In Copilot, save an attachment the wiki needs to `raw/` yourself.
- **For a question**, with no source: just ask. The answer stays in the chat; nothing is written into the wiki.

**Which reader for Drive in Claude Code.** `/wiki:bind-reader` suggests Google's server. Choose the claude.ai connector instead if the folders hold small files that can't be read as text (`.drawio`, `.svg`, archives): one under about 37 KB may come back from Google's server in a form the wiki can't save, and is then skipped (larger files are saved by both). Google's server downloads files up to 10 MB.

## Read-only
Google's sign-in page must list only read access. **Decline it if it asks for more**, also if it comes up later. With a read-only sign-in Google refuses every change, whatever tool is called.

Copilot keeps the secret and the sign-in in its own store, Claude Code in the system keychain or its credentials file. The guard doesn't cover reads of those stores. To undo a sign-in, remove the app's access in your [Google account](https://myaccount.google.com/connections).

## If it fails

| You see | Do this |
|---|---|
| **HTTP 403** after a good sign-in | A service isn't switched on in your project. Open its page, choose the **same project** as your client, and enable both: [Gmail](https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,gmailmcp.googleapis.com), [Drive](https://console.cloud.google.com/flows/enableapi?apiid=drive.googleapis.com,drivemcp.googleapis.com), [Calendar](https://console.cloud.google.com/flows/enableapi?apiid=calendar-json.googleapis.com,calendarmcp.googleapis.com), [Tasks](https://console.cloud.google.com/flows/enableapi?apiid=tasks.googleapis.com,tasksmcp.googleapis.com). |
| **`invalid token`** | Open [your clients](https://console.cloud.google.com/auth/clients) and select **Use this client for an AI-powered agent**. If you can't change it there, create a new client (step 1). |
| The server looks connected, but every call fails | It shows its tools before you sign in too. Sign in again: `/mcp auth <server>` in Copilot, `/mcp` in Claude Code. |
| You have to sign in again every week | The project isn't in Personal mode. Create the client again with the link in step 1. |
| Denied tools show up again in Claude Code | `.claude/settings.json` isn't valid JSON (often a comma after the last item), so Claude Code ignores the whole file. Fix it and start `claude` again. |

## Why this route
The decision is `docs/adr.md`, 26. Not taken:

- **Only the claude.ai connectors:** they exist only in Claude, so Copilot needs another route.
- **A reader over the `gwscli` CLI:** a closed program that calls itself unstable, with a hook and a guard word in every wiki.
- **A reader plugin of our own** for the same servers: its code would do the paging and remove duplicates, which the model does now, but it is about 6,000 lines to maintain.

No tool shows the access Google granted, so a source's Check reports read-only as not verified: it rests on the sign-in page, the deny rules and, in Copilot, the tool filter.

## What has been checked
2026-12-19 and 20, with personal accounts: all four servers in Copilot CLI 1.0.129 and Claude Code on Linux, with no new sign-in the next morning; Gmail in Copilot CLI on Windows. 2026-12-24: Drive in Claude Code on Windows (added at user scope, signed in read-only, its write tools denied). Not checked: the one-page setup in step 1, which is from Google's guide (the projects used here were set up by hand, with the same settings).
