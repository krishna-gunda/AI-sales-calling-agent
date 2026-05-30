"""
classification_service.py — Lead Intent & Status Classifier
=============================================================
WHY THIS FILE EXISTS:
  After each AI conversation turn, we need to answer two questions:
    1. What is the lead's current STATUS? (Interested / Not Interested / etc.)
    2. What WHATSAPP MESSAGE should we send? (meeting / portfolio / none)

  This service uses GPT to analyze the conversation and classify both.
  It's a SEPARATE service because classification is a distinct concern
  from conversation — clean separation of responsibilities.

ARCHITECTURE:
  call_routes.py → classification_service.classify_conversation()
                 → Sends conversation to OpenAI with a classifier prompt
                 → Returns structured JSON with status + whatsapp_type

HOW IT COMMUNICATES:
  - Input:  full conversation history (list of messages)
  - Output: dict with "status", "whatsapp_action", "confidence", "reason"

WHY USE GPT FOR CLASSIFICATION?
  Rule-based classification (keyword matching) breaks easily.
  GPT understands context, nuance, and sarcasm much better.
  e.g., "I'll think about it" → Rule-based might say "Interested"
        but GPT correctly identifies it as "Follow-up Required"
"""

import os
import json
import openai
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()
client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# The complete list of valid lead statuses
VALID_STATUSES = [
    "Interested",
    "Not Interested",
    "No Answer",
    "Follow-up Required",
    "Meeting Scheduled",
    "New"
]

# Classification prompt — tells GPT to act as a classifier, not a chatbot
CLASSIFICATION_PROMPT = """
You are a sales conversation analyzer. Your job is to analyze a sales conversation
and classify the lead's intent and status.

Analyze the conversation and respond with ONLY a valid JSON object (no explanation, 
no markdown, no backticks — just raw JSON).

JSON format:
{
  "status": "<one of: Interested | Not Interested | No Answer | Follow-up Required | Meeting Scheduled>",
  "whatsapp_action": "<one of: meeting | portfolio | none>",
  "confidence": "<high | medium | low>",
  "reason": "<one short sentence explaining your classification>"
}

Classification rules:
- "Meeting Scheduled" → Lead explicitly agreed to a meeting with a date/time
- "Interested" → Lead showed interest but no meeting yet
- "Not Interested" → Lead clearly declined or said not interested
- "No Answer" → Conversation never really started or lead was unresponsive
- "Follow-up Required" → Lead said maybe/later/needs more info

WhatsApp action rules:
- "meeting" → If a meeting was scheduled (send meeting confirmation)
- "portfolio" → If lead wants more info/details but no meeting yet
- "none" → If not interested or conversation is still early/neutral
"""


def classify_conversation(history: List[Dict]) -> Dict:
    """
    Analyzes the conversation and returns a classification result.
    
    This is called at the end of each conversation turn (or when the
    conversation seems to be concluding) to update the lead's status.
    
    Args:
        history: List of messages like [{"role": "agent", "content": "..."}, ...]
    
    Returns:
        Dict with keys: status, whatsapp_action, confidence, reason
    """
    if not history:
        # No conversation happened yet
        return {
            "status": "New",
            "whatsapp_action": "none",
            "confidence": "low",
            "reason": "No conversation has taken place yet."
        }
    
    # Format the conversation into a readable transcript for GPT
    transcript = format_transcript(history)
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": CLASSIFICATION_PROMPT},
                {"role": "user", "content": f"Analyze this sales conversation:\n\n{transcript}"}
            ],
            max_tokens=150,
            temperature=0.1,  # Low temperature = more consistent, less creative
        )
        
        raw_response = response.choices[0].message.content.strip()
        
        # Parse the JSON response from GPT
        result = json.loads(raw_response)
        
        # Validate the status field (safety check)
        if result.get("status") not in VALID_STATUSES:
            result["status"] = "Follow-up Required"
        
        # Validate whatsapp_action field
        if result.get("whatsapp_action") not in ["meeting", "portfolio", "none"]:
            result["whatsapp_action"] = "none"
        
        return result
    
    except json.JSONDecodeError:
        # GPT returned something that's not valid JSON
        # Fall back to keyword-based classification
        return fallback_classify(history)
    
    except Exception as e:
        return {
            "status": "Follow-up Required",
            "whatsapp_action": "none",
            "confidence": "low",
            "reason": f"Classification error: {str(e)}"
        }


def format_transcript(history: List[Dict]) -> str:
    """
    Converts conversation history list into a readable transcript string.
    
    Input:  [{"role": "agent", "content": "Hi there!"}, {"role": "lead", "content": "Hello"}]
    Output: "Agent: Hi there!\nLead: Hello\n"
    """
    transcript = ""
    for msg in history:
        role = msg.get("role", "unknown").capitalize()
        content = msg.get("content", "")
        transcript += f"{role}: {content}\n"
    return transcript.strip()


def fallback_classify(history: List[Dict]) -> Dict:
    """
    Simple keyword-based classification as a fallback when GPT fails.
    Not as accurate as GPT but better than returning an error.
    
    This is a great example of defensive programming — always have a backup.
    """
    # Combine all lead messages into one text blob for keyword search
    lead_messages = " ".join([
        msg.get("content", "").lower()
        for msg in history
        if msg.get("role") == "lead"
    ])
    
    # Check for negative signals
    negative_words = ["not interested", "no thanks", "not now", "don't want", "remove me"]
    if any(word in lead_messages for word in negative_words):
        return {
            "status": "Not Interested",
            "whatsapp_action": "none",
            "confidence": "medium",
            "reason": "Lead expressed disinterest (fallback classification)"
        }
    
    # Check for meeting signals
    meeting_words = ["book", "schedule", "meeting", "demo", "appointment", "confirmed", "sounds good"]
    if any(word in lead_messages for word in meeting_words):
        return {
            "status": "Meeting Scheduled",
            "whatsapp_action": "meeting",
            "confidence": "medium",
            "reason": "Lead agreed to a meeting (fallback classification)"
        }
    
    # Check for portfolio/info signals
    info_words = ["send", "more info", "details", "brochure", "portfolio", "pricing", "learn more"]
    if any(word in lead_messages for word in info_words):
        return {
            "status": "Interested",
            "whatsapp_action": "portfolio",
            "confidence": "medium",
            "reason": "Lead requested more information (fallback classification)"
        }
    
    # Default: needs follow up
    return {
        "status": "Follow-up Required",
        "whatsapp_action": "none",
        "confidence": "low",
        "reason": "Unable to classify clearly (fallback classification)"
    }
