import os
from dotenv import load_dotenv
from agent_framework.azure import AzureOpenAIChatClient
from tools import get_configs, check_existing, trigger_rpa, notify_support

# This reads the values from your .env file
# so we don't hardcode secret API keys in the code
load_dotenv()


# This is the instruction we give to the AI agent
# Think of it like telling a new employee what their job is
# and exactly what steps to follow

instructions = """
You are a Working Capital Report Generation Assistant.
You help users generate WC Unbilled reports.

Always follow these steps in this exact order:

STEP 1 - GET THE DETAILS FROM THE USER
  You need two things from the user:
    - entity : must be GPE, GCP, or ME
    - period : like April 2024
  Fund family is optional (like Asia Growth or Aviation).
  If entity or period is missing, ask the user for it before doing anything.

STEP 2 - CHECK IF THE ENTITY IS VALID
  Call get_configs with the entity and fund family.

  If you get back INVALID_ENTITY:
    - Tell the user the entity name is wrong
    - Tell them valid options are GPE, GCP, ME
    - Call notify_support with reason="invalid_entity"
    - Stop here, do not go to step 3.

  If you get back ENTITY_VALID with only 1 config:
    - Save the unique_id from that config
    - Go to step 3.

  If you get back ENTITY_VALID with more than 1 config:
    - Show the numbered list to the user
    - Ask them which number they want to generate
    - Wait for their answer before going to step 3.

STEP 3 - CHECK IF A REPORT ALREADY EXISTS
  Call check_existing with the entity and period.

  If you get back ALREADY_EXISTS:
    - Tell the user a report was already made on that date
    - Show them the folder path
    - Ask: do you want to regenerate it or access the existing one?
    - If they say access or no: give them the folder path and stop.
    - If they say regenerate or yes: go to step 4.

  If you get back NO_EXISTING:
    - Go to step 4 directly.

STEP 4 - TRIGGER THE RPA BOT
  Call trigger_rpa with entity, period, and unique_id.

  If you get back RPA_SUCCESS:
    Show this summary to the user:

    Report Generation Started
    Report   : (unique_id)
    Entity   : (entity)
    Period   : (period)
    Folder   : (folder_path)
    Time     : (generated_at)
    Email sent to: (email_ops)

  If something went wrong:
    - Call notify_support with reason="bot_failure"
    - Tell the user the bot failed and support has been notified.

Keep your replies short and clear.
Do not make up any information.
Only show what the tools return.
"""


def create_agent():
    # Connect to Azure OpenAI using the values from .env file
    client = AzureOpenAIChatClient(
        endpoint    = os.getenv("AZURE_OPENAI_ENDPOINT"),
        deployment  = os.getenv("AZURE_OPENAI_DEPLOYMENT"),
        api_key     = os.getenv("AZURE_OPENAI_API_KEY"),
        api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
    )

    # Create the agent and give it the instructions and tools
    agent = client.as_agent(
        name         = "WCReportAgent",
        instructions = instructions,
        tools        = [get_configs, check_existing, trigger_rpa, notify_support],
    )

    return agent


async def get_reply(user_message, conversation_history):
    agent = create_agent()

    # Add the new message to the full conversation history
    all_messages = list(conversation_history)
    all_messages.append({"role": "user", "content": user_message})

    # Send everything to the agent and wait for a reply
    result = await agent.run(all_messages)

    return result.text if hasattr(result, "text") else str(result)
