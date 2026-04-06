import asyncio
import os
from database import create_database
from agent import get_reply


def show_welcome_message():
    print("")
    print("=" * 50)
    print("  WC Report Generation Assistant")
    print("=" * 50)
    print("  You can say things like:")
    print("  > Generate WC report for GPE for April 2024")
    print("  > Run report for GCP Aviation for March 2024")
    print("  > Generate WC report for ME for January 2024")
    print("  Type 'exit' to quit")
    print("=" * 50)
    print("")


async def start_chat():

    # On the very first run, load Excel data into the database
    # After that wc.db already exists so we skip this step
    if not os.path.exists("wc.db"):
        print("Setting up database for the first time...")
        create_database()

    show_welcome_message()

    # This list stores the full conversation
    # so the agent remembers what was said earlier
    conversation_history = []

    # Keep looping until the user types exit
    while True:

        # Wait for the user to type something
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        # If the user just pressed Enter without typing, ask again
        if not user_input:
            continue

        # Let the user exit
        if user_input.lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        # Send the message to the agent and print the reply
        print("Agent: thinking...\n")

        try:
            reply = await get_reply(user_input, conversation_history)
            print(f"Agent: {reply}\n")

            # Save this round of conversation to the history list
            conversation_history.append({"role": "user",      "content": user_input})
            conversation_history.append({"role": "assistant",  "content": reply})

        except Exception as error:
            print(f"Agent: Something went wrong - {error}\n")


# This is the entry point of the program
# asyncio.run is needed because our agent uses async functions
if __name__ == "__main__":
    asyncio.run(start_chat())
