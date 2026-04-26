import asyncio
import aiohttp
import json

# ===========================================
#  >>> ENTER YOUR DETAILS HERE <<<
# ===========================================
USER_TOKEN = "MTM5OTAxODkyMDE4MjE1NzM1NQ.GR3JmH.xxnicualWwAaATe9hS8FxUvQ59QypLBMMnam7I" 
# The specific DM Channel ID you want to clear
DM_CHANNEL_ID = 1496922268167835668 
# Set to True/False. Only delete messages sent by the account owner?
DELETE_ONLY_MY_MESSAGES = True 
# ===========================================

# Your User ID (fetched automatically, but you can paste it if you know it)
MY_USER_ID = None 

HEADERS = {
    "Authorization": USER_TOKEN,
    "Content-Type": "application/json"
}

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
    """If you don't have a DM Channel ID, try finding one by a username. (Less reliable)"""
    # First, get the list of your DM channels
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
    """Deletes messages from a specific DM channel."""
    deleted_count = 0
    failed_count = 0
    before = None

    while True:
        url = f"https://discord.com/api/v9/channels/{channel_id}/messages?limit=100"
        if before:
            url += f"&before={before}"

        async with session.get(url, headers=HEADERS) as resp:
            if resp.status == 429: # Rate limited
                retry_after = json.loads(await resp.text()).get("retry_after", 1)
                print(f"Rate limited. Waiting for {retry_after:.2f} seconds...")
                await asyncio.sleep(retry_after)
                continue
            elif resp.status != 200:
                print(f"Error fetching messages: {resp.status} - {await resp.text()}")
                break

            messages = await resp.json()
            if not messages:
                print("No more messages found in this channel.")
                break

            print(f"Fetched {len(messages)} messages...")
            for msg in messages:
                # Delete only own messages if the flag is set
                if DELETE_ONLY_MY_MESSAGES and msg["author"]["id"] != MY_USER_ID:
                    continue

                delete_url = f"https://discord.com/api/v9/channels/{channel_id}/messages/{msg['id']}"
                async with session.delete(delete_url, headers=HEADERS) as delete_resp:
                    if delete_resp.status == 204:
                        deleted_count += 1
                        print(f"  Deleted message {msg['id']}. Total deleted: {deleted_count}")
                    elif delete_resp.status == 429:
                        retry_after = json.loads(await delete_resp.text()).get("retry_after", 1)
                        print(f"  Rate limited on delete. Waiting {retry_after:.2f}s...")
                        await asyncio.sleep(retry_after)
                    else:
                        failed_count += 1
                        print(f"  Failed to delete {msg['id']}: {delete_resp.status}")

                # Small delay to be gentle to the API
                await asyncio.sleep(0.5)

            # Get the ID of the last message for the next batch
            before = messages[-1]["id"]

    return deleted_count, failed_count

async def main():
    async with aiohttp.ClientSession() as session:
        await get_my_user_id(session)

        # Get Channel ID: Use the one you provided or try to find by username
        target_channel_id = DM_CHANNEL_ID
        if not target_channel_id:
            # Example: target_channel_id = await get_dm_channel_id(session, "friend_username")
            print("ERROR: No DM_CHANNEL_ID provided. Please set it in the script.")
            return

        print(f"Starting to delete messages from channel: {target_channel_id}")
        deleted, failed = await delete_messages(session, target_channel_id)
        
        print("-" * 30)
        print(f"Operation complete. Deleted: {deleted}, Failed: {failed}")

if __name__ == "__main__":
    asyncio.run(main())
