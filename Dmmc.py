import asyncio
import aiohttp
import json

# ===========================================
#  >>> ENTER YOUR DETAILS HERE <<<
# ===========================================
USER_TOKEN = "YOUR_USER_TOKEN_HERE" 
DM_CHANNEL_ID = 1496922268167835668   # The DM channel ID
DELETE_ONLY_MY_MESSAGES = True        # Set to False to delete all messages
# ===========================================

MY_USER_ID = None 

HEADERS = {
    "Authorization": USER_TOKEN,
    "Content-Type": "application/json"
}

# Settings for retry on delete rate limits
MAX_RETRIES = 5          # How many times to retry a single message
BASE_DELAY = 1.0         # Seconds between normal delete attempts (to avoid hitting limits)
RETRY_BASE_DELAY = 1.5   # Base delay for exponential backoff after a 429

async def get_my_user_id(session):
    """Fetches the user's own ID."""
    global MY_USER_ID
    async with session.get("https://discord.com/api/v9/users/@me", headers=HEADERS) as resp:
        if resp.status == 200:
            user_data = await resp.json()
            MY_USER_ID = user_data["id"]
            print(f"Fetched your User ID: {MY_USER_ID}")
        else:
            print(f"Failed to fetch user ID. Status: {resp.status}. Check your token.")
            raise SystemExit()

async def get_dm_channel_id(session, username):
    """Finds a DM channel ID from a username (if needed)."""
    async with session.get("https://discord.com/api/v9/users/@me/channels", headers=HEADERS) as resp:
        if resp.status == 200:
            channels = await resp.json()
            for channel in channels:
                recipients = channel.get("recipients", [])
                for user in recipients:
                    if user["username"].lower() == username.lower():
                        return channel["id"]
        else:
            print(f"Failed to fetch DMs. Status: {resp.status}")
    return None

async def delete_messages(session, channel_id):
    """Deletes messages with proper rate-limit handling (retries)."""
    deleted_count = 0
    failed_count = 0
    before = None

    while True:
        url = f"https://discord.com/api/v9/channels/{channel_id}/messages?limit=100"
        if before:
            url += f"&before={before}"

        async with session.get(url, headers=HEADERS) as resp:
            if resp.status == 429:
                retry_after = (await resp.json()).get("retry_after", 1)
                print(f"Rate limited on fetch. Waiting {retry_after:.2f}s...")
                await asyncio.sleep(retry_after)
                continue
            elif resp.status != 200:
                print(f"Error fetching messages: {resp.status} - {await resp.text()}")
                break

            messages = await resp.json()
            if not messages:
                print("No more messages in this channel.")
                break

            print(f"Fetched {len(messages)} messages...")
            for msg in messages:
                if DELETE_ONLY_MY_MESSAGES and msg["author"]["id"] != MY_USER_ID:
                    continue

                delete_url = f"https://discord.com/api/v9/channels/{channel_id}/messages/{msg['id']}"

                # Retry loop for the same delete request
                success = False
                for attempt in range(1, MAX_RETRIES + 1):
                    async with session.delete(delete_url, headers=HEADERS) as delete_resp:
                        if delete_resp.status == 204:
                            deleted_count += 1
                            print(f"  Deleted {msg['id']}. Total: {deleted_count}")
                            success = True
                            break
                        elif delete_resp.status == 429:
                            retry_after = (await delete_resp.json()).get("retry_after", 1)
                            wait = max(retry_after, RETRY_BASE_DELAY * (2 ** (attempt - 1)))
                            print(f"  Rate limited on delete. Attempt {attempt}/{MAX_RETRIES}. Waiting {wait:.2f}s...")
                            await asyncio.sleep(wait)
                        else:
                            print(f"  Failed to delete {msg['id']}: HTTP {delete_resp.status}")
                            failed_count += 1
                            break  # don't retry on non‑429 errors

                if not success and msg['id'] not in locals():  # already handled break on non‑429
                    continue
                # After successful delete (or final failure), wait a small baseline delay
                # This prevents hammering the API too fast.
                await asyncio.sleep(BASE_DELAY)

            # Move to previous batch
            before = messages[-1]["id"]

    return deleted_count, failed_count

async def main():
    async with aiohttp.ClientSession() as session:
        await get_my_user_id(session)

        target_channel_id = DM_CHANNEL_ID
        if not target_channel_id:
            # If you prefer to use a username, call get_dm_channel_id() here
            print("ERROR: No DM_CHANNEL_ID provided. Set it in the script.")
            return

        print(f"Deleting messages from channel: {target_channel_id}")
        deleted, failed = await delete_messages(session, target_channel_id)
        
        print("-" * 30)
        print(f"Done. Deleted: {deleted}, Failed: {failed}")

if __name__ == "__main__":
    asyncio.run(main())
