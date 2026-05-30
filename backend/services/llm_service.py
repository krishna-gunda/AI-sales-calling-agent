"""
llm_service.py — OpenAI Conversation Engine
=============================================
WHY THIS FILE EXISTS:
  This is the BRAIN of the entire project. It handles all communication
  with OpenAI's API to power the AI sales agent.

  By isolating all OpenAI calls here, we get:
  ✅ Easy to swap OpenAI for another model (Gemini, Claude, etc.)
  ✅ All prompt engineering in one place
  ✅ Clean error handling for API failures
  ✅ Reusable across multiple routes

ARCHITECTURE:
  call_routes.py → llm_service.run_sales_conversation()
                 → Loads prompt from prompts/sales_prompt.txt
                 → Calls OpenAI Chat Completions API
                 → Returns AI response text

HOW IT COMMUNICATES:
  - Input:  lead info + conversation history + new user message
  - Output: AI agent response text (string)
  
IMPORTANT CONCEPTS FOR BEGINNERS:
  - "messages" in OpenAI API = the conversation history
  - "system" role = instructions for the AI (the prompt)
  - "user" role = what the lead/human said
  - "assistant" role = what the AI said previously
  - We send ALL history on every request (OpenAI is stateless)
"""

import os
import openai
from typing import List, Dict
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Initialize the OpenAI client
# The API key is read from the OPENAI_API_KEY environment variable
client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Path to the sales prompt template file
PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts/sales_prompt.txt")


def load_sales_prompt(lead_name: str, lead_company: str) -> str:
    """
    Loads the sales prompt template and injects lead-specific context.
    
    Why inject lead info into the prompt?
    The AI needs to know WHO it's talking to so it can personalize.
    "Hi John from Acme Corp" sounds much more human than "Hi there."
    
    Args:
        lead_name:    Lead's full name (e.g., "Priya Sharma")
        lead_company: Lead's company name (e.g., "TechStartup Pvt Ltd")
    
    Returns:
        Complete system prompt string with lead context injected
    """
    try:
        with open(PROMPT_PATH, "r", encoding="utf-8") as f:
            prompt_template = f.read()
        
        # Replace the placeholder {lead_context} with actual lead info
        lead_context = f"Name: {lead_name}, Company: {lead_company or 'Unknown Company'}"
        return prompt_template.replace("{lead_context}", lead_context)
    
    except FileNotFoundError:
        # Fallback prompt if the file is missing
        return f"""You are Alex, a friendly AI sales rep for InnovateTech Solutions.
        You're speaking with {lead_name} from {lead_company}.
        Be natural, helpful, and guide the conversation toward booking a demo meeting.
        Keep responses under 80 words."""


def build_openai_messages(
    system_prompt: str,
    history: List[Dict],
    new_user_message: str
) -> List[Dict]:
    """
    Converts our internal conversation format to OpenAI's expected format.
    
    Our internal format: [{"role": "agent", "content": "Hello..."}, ...]
    OpenAI format:       [{"role": "assistant", "content": "Hello..."}, ...]
    
    Note: We map "agent" → "assistant" because OpenAI uses "assistant"
    
    Args:
        system_prompt:    The full sales prompt with lead context
        history:          Previous conversation messages
        new_user_message: What the lead just typed
    
    Returns:
        List of messages in OpenAI format
    """
    messages = [{"role": "system", "content": system_prompt}]
    
    # Convert and add all previous messages
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        
        # Map our internal "agent" role to OpenAI's "assistant"
        if role == "agent":
            role = "assistant"
        elif role == "lead":
            role = "user"
        
        messages.append({"role": role, "content": content})
    
    # Add the new message from the lead
    messages.append({"role": "user", "content": new_user_message})
    
    return messages


def run_sales_conversation(
    lead_name: str,
    lead_company: str,
    history: List[Dict],
    user_message: str
) -> str:
    """
    MAIN FUNCTION — Powers the AI sales conversation.
    
    This sends the full conversation to OpenAI and gets the AI's response.
    Called every time the lead sends a message.
    
    Args:
        lead_name:    Who we're talking to
        lead_company: Their company
        history:      All previous messages in this session
        user_message: What the lead just said
    
    Returns:
        The AI agent's response as a string
    
    Raises:
        Exception if OpenAI API call fails
    """
    # Step 1: Load and personalize the prompt
    system_prompt = load_sales_prompt(lead_name, lead_company)
    
    # Step 2: Build the full message list for OpenAI
    messages = build_openai_messages(system_prompt, history, user_message)
    
    # Step 3: Call the OpenAI API
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",  # Cost-effective, fast, smart enough for sales
            messages=messages,
            max_tokens=200,       # Keeps responses concise (as per our prompt)
            temperature=0.8,      # Slightly creative = more natural conversation
        )
        
        # Extract the text response from the API response object
        ai_response = response.choices[0].message.content.strip()
        return ai_response
    
    except openai.AuthenticationError:
        return "⚠️ OpenAI API key is invalid. Please check your .env file."
    
    except openai.RateLimitError:
        return "⚠️ API rate limit reached. Please wait a moment and try again."
    
    except Exception as e:
        return f"⚠️ AI service error: {str(e)}"


def generate_opening_message(lead_name: str, lead_company: str) -> str:
    """
    Generates the AI's very FIRST message to open the sales conversation.
    
    This is called when a new conversation session starts —
    before the lead has said anything.
    
    Returns a warm, personalized greeting.
    """
    system_prompt = load_sales_prompt(lead_name, lead_company)
    
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user", 
            "content": f"[START CALL] You're now speaking with {lead_name} from {lead_company}. Greet them warmly and briefly introduce yourself and InnovateTech. Ask one open question about their business challenges."
        }
    ]
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            max_tokens=150,
            temperature=0.9,
        )
        return response.choices[0].message.content.strip()
    
    except Exception as e:
        # Fallback greeting if API fails
        company = lead_company or "your company"
        return (
            f"Hi {lead_name}! This is Alex from InnovateTech Solutions. "
            f"Thanks for taking my call today! I'd love to learn more about {company} — "
            f"what are some of the biggest operational challenges you're facing right now?"
        )
