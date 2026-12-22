# Google setup: Gmail, Drive, Calendar and Tasks

How to let a wiki read your Google account through Google's own servers, in Copilot CLI and Claude Code. The steps use **Gmail** as the example; for the other services the steps are the same, with the blocks under "Drive, Calendar and Tasks" below.

**Do you need this?**

| You use | Gmail | Drive | Calendar | Tasks |
|---|---|---|---|---|
| Copilot CLI | yes | yes | yes | yes |
| Claude Code | no: connect Gmail in claude.ai (Settings → Connectors), which can also download attachments | recommended; the claude.ai connector works too | no, the claude.ai connector works (block its write tools, last list below) | yes |

You do step 1 once per Google account, and step 2 or 3 once in each client on each computer. All access is **read-only**.

## 1. Google Cloud: create your sign-in client
Google asks for a small project of your own, so that the sign-in belongs to you. One page does it all:

1. Open **[Google's setup page for personal use](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true)**, signed in with the Google account the wiki should read.
2. Under **Select Project**, choose **Create a new project**.
3. Give the client a **name**, such as `wiki`.
4. Check that **Application type** is **Desktop app** and that **Use this client for an AI-powered agent** is selected.
5. Agree to Google's user data policy and click **Continue**. Google now switches on the services and creates the client.
6. Copy the **Client ID** and the **Client Secret** to your password manager. Never put the secret in a wiki, a repository or a chat.

This is Google's "Personal mode": the client works only for your own account, and needs no approval from Google. Source: [Google's guide](https://developers.google.com/workspace/guides/configure-mcp-servers), "Quick setup for personal use".

## 2. Copilot CLI
**Add the server.** Open `~/.copilot/mcp-config.json` (on Windows `C:\Users\<you>\.copilot\mcp-config.json`; create it if it isn't there). Paste this and put your client ID in. If the file already has servers, add only the `"google_gmail"` part beside them.
```json
{
  "mcpServers": {
    "google_gmail": {
      "type": "http", "url": "https://gmailmcp.googleapis.com/mcp/v1",
      "oauthClientId": "<client id>", "oauthPublicClient": false,
      "oauthScopes": ["https://www.googleapis.com/auth/gmail.readonly"],
      "auth": {"redirectPort": 53683},
      "tools": ["search_threads", "get_thread", "get_message", "list_labels"]
    }
  }
}
```
Keep the name `google_gmail`: the wiki knows the server by it. `tools` lists what Copilot may use, so it never sees the tools that send or change mail.

**Sign in.** The first try always fails, because Copilot asks for the client secret only afterwards:
1. Start `copilot` and type `/mcp auth google_gmail`.
2. Your browser opens. Sign in, and check that Google asks only for **read** access (see "Read-only" below).
3. Copilot says **Authentication failed**. On that screen press `e`, enter the client secret, and sign in once more.

**Check that it works.** Start `copilot` in a wiki and ask:
```text
Use google_gmail to list my Gmail labels. Answer here only.
```
Choose "Yes, and don't ask again" when Copilot asks about this read tool (never for a write tool). You should get your labels.

## 3. Claude Code
**Add the server.** Put your client ID in this command and run it in a terminal (on Windows in Git Bash). It asks for the client secret.
```
claude mcp add-json --scope user google_gmail '{"type":"http","url":"https://gmailmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/gmail.readonly"}}' --client-secret
```

**Sign in.** Start `claude`, type `/mcp`, choose `google_gmail` and sign in. Check that Google asks only for **read** access.

**Block the write tools.** Claude Code lists the server's tools for sending and changing mail too. Google refuses them with a read-only sign-in; these lines keep them out of the session as well. If you use Gmail as a source, `/wiki:bind-reader` gives you them, so skip this. Otherwise add them to `permissions.deny` in the **wiki's own** `.claude/settings.json`:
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

**Check that it works.** Start `claude` in a wiki and ask the same question as in step 2.

## 4. Use it in a wiki
- **As a source**, read into the wiki's pages: `/wiki:add-source gmail`, then `/wiki:bind-reader <key>`. A wiki that already has the source needs only `/wiki:bind-reader <key>`. In Claude Code it suggests the claude.ai connector for Gmail; choose `google_gmail` if you don't need attachments. In Copilot, save an attachment the wiki needs to `raw/` yourself.
- **For a question**, with no source: just ask. The answer stays in the chat; nothing is written into the wiki.

## Read-only
Google's sign-in page must list only read access. **Decline it if it asks for more**, also if it comes up later. With a read-only sign-in Google refuses every change, whatever tool is called.

Copilot keeps the secret and the sign-in in its own store, Claude Code in the system keychain or its credentials file. The guard doesn't cover reads of those stores. To undo a sign-in, remove the app's access in your [Google account](https://myaccount.google.com/connections).

## If it fails

| You see | Do this |
|---|---|
| **HTTP 403** after a good sign-in | A service isn't switched on in your project. Open [this page for Gmail](https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,gmailmcp.googleapis.com), choose the **same project** as your client, and enable both. The other services' pages are below. |
| **`invalid token`** | Open [your clients](https://console.cloud.google.com/auth/clients) and select **Use this client for an AI-powered agent**. If you can't change it there, create a new client (step 1). |
| The server looks connected, but every call fails | It shows its tools before you sign in too. Sign in again: `/mcp auth google_gmail` in Copilot, `/mcp` in Claude Code. |
| You have to sign in again every week | The project isn't in Personal mode. Create the client again with the link in step 1. |

## Drive, Calendar and Tasks
The client from step 1 works for these too. Follow the same steps with the blocks below, and sign in to each server by its name (`/mcp auth google_drive`, and so on). Keep `/mcp/v1` in the addresses: `/mcp/v1self` leaves results out without saying so.

**Copilot CLI**, for `~/.copilot/mcp-config.json`; keep the ones you want, beside `google_gmail`:
```json
{
  "mcpServers": {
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

**Claude Code**, one command per service:
```
claude mcp add-json --scope user google_drive '{"type":"http","url":"https://drivemcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/drive.readonly"}}' --client-secret
claude mcp add-json --scope user google_calendar '{"type":"http","url":"https://calendarmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/calendar.calendarlist.readonly https://www.googleapis.com/auth/calendar.events.readonly"}}' --client-secret
claude mcp add-json --scope user google_tasks '{"type":"http","url":"https://tasksmcp.googleapis.com/mcp/v1","oauth":{"clientId":"<client id>","callbackPort":53682,"scopes":"https://www.googleapis.com/auth/tasks.readonly"}}' --client-secret
```

**If you get HTTP 403**, enable the service in your project: [Drive](https://console.cloud.google.com/flows/enableapi?apiid=drive.googleapis.com,drivemcp.googleapis.com), [Calendar](https://console.cloud.google.com/flows/enableapi?apiid=calendar-json.googleapis.com,calendarmcp.googleapis.com), [Tasks](https://console.cloud.google.com/flows/enableapi?apiid=tasks.googleapis.com,tasksmcp.googleapis.com).

**Which reader for Drive in Claude Code.** `/wiki:bind-reader` suggests Google's server. Choose the claude.ai connector instead if the folders hold small files that can't be read as text (`.drawio`, `.svg`, archives): one under about 37 KB may come back from Google's server in a form the wiki can't save, and is then skipped (not seen yet; larger files are saved by both). Google's server downloads files up to 10 MB.

**Write tools to block in Claude Code**, in the wiki's own `.claude/settings.json` (for a Drive source, `/wiki:bind-reader` gives you them).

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

## What has been checked
2026-12-19 and 20, with personal accounts: all four servers in Copilot CLI 1.0.129 and Claude Code on Linux, with no new sign-in the next morning; Gmail in Copilot CLI on Windows. Not checked: Claude Code on Windows; the one-page setup in step 1, which is from Google's guide (the projects used here were set up by hand, with the same settings).
