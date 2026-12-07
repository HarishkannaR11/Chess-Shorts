import os
import json
import logging
from typing import Dict, Any
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

logger = logging.getLogger(__name__)

_client = None


def _get_client() -> Groq:
    # Created lazily so that importing this module (e.g. to run the Flash or
    # Series formats) doesn't require GROQ_API_KEY to be set.
    global _client
    if _client is None:
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    return _client


def _build_narration_prompt(puzzle: Dict[str, Any]) -> str:
    player = puzzle.get("player", "Magnus Carlsen")
    opponent = puzzle.get("opponent", "Unknown")
    event = puzzle.get("event", "World Championship")
    year = puzzle.get("year", "2023")
    tactic = puzzle.get("tactic", "brilliant tactic")

    return f"""You are writing a viral chess YouTube Short narration script for TEXT-TO-SPEECH.
Write as a passionate chess commentator speaking naturally, not as written prose.
No chess notation, no coordinates, no symbols. Use plain language anyone can follow.
Make it feel like a real human storyteller: vivid, clear, and suspenseful.

Narrative structure (30 seconds total, ~75 words max):
1. HOOK (0-3s): one shocking statement that creates instant curiosity.
2. SETUP (3-13s): who is playing, where, and what is at stake.
3. TENSION (13-18s): the position feels balanced but danger is building.
4. REVEAL (18-26s): the brilliant decisive idea and why it matters.
5. LESSON (26-28s): one memorable takeaway.
6. CTA (28-30s): short follow call to action.

Voice/style rules:
- Conversational and natural for speech.
- Vary sentence rhythm (short punch + medium explanation).
- No robotic filler phrases, no generic hype spam.
- Do NOT invent moves or facts not implied by context.
- Keep chess explanations accurate and simple.

Game context (use only this):
- Featured player: {player}
- Opponent: {opponent}
- Event: {event}
- Year: {year}
- Known tactical theme: {tactic}

Return ONLY JSON with this exact schema:
{{
  "hook": "max 10 words",
  "setup": "max 22 words",
  "tension": "max 16 words",
  "reveal": "max 22 words",
  "lesson": "max 10 words",
  "cta": "max 10 words, invite to follow Knightify Chess",
  "full_script": "all sections joined as one flowing paragraph, <= 80 words",
  "title": "under 60 chars, include {player}",
  "description": "2 sentences, no hashtags",
  "tags": ["chess", "{str(player).lower().split()[0]}", "chessshorts", "tactics", "grandmaster"],
  "scenes": [
    {{
      "time": 0.0,
      "section": "hook",
      "text": "same as hook",
      "visual_prompt": "Vertical 9:16 cinematic chess scene. Dramatic opening moment, clear board focus, strong contrast, mobile-readable composition, no text clutter.",
      "on_screen_text": "max 4 words"
    }},
    {{
      "time": 3.0,
      "section": "setup",
      "text": "same as setup",
      "visual_prompt": "Establish players and stakes with clean chessboard framing, subtle camera push-in, consistent piece style, high clarity.",
      "on_screen_text": "max 4 words"
    }},
    {{
      "time": 10.0,
      "section": "tension",
      "text": "same as tension",
      "visual_prompt": "Build suspense around the critical position, emphasize threatened king area and key pieces, maintain board readability.",
      "on_screen_text": "max 4 words"
    }},
    {{
      "time": 15.0,
      "section": "reveal",
      "text": "same as reveal",
      "visual_prompt": "Highlight the decisive move with clear glow and smooth transition, no confusing effects, preserve correct piece positions.",
      "on_screen_text": "max 4 words"
    }},
    {{
      "time": 23.0,
      "section": "lesson",
      "text": "same as lesson",
      "visual_prompt": "Show final position and key lesson visually, calm but impactful composition, clean and professional.",
      "on_screen_text": "max 4 words"
    }},
    {{
      "time": 28.0,
      "section": "cta",
      "text": "same as cta",
      "visual_prompt": "Closing branded frame with subtle motion and strong contrast, clear end-card feel without covering board details.",
      "on_screen_text": "max 4 words"
    }}
  ]
}}"""


def _fallback_script(puzzle: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic fallback if the LLM fails; keeps pipeline working."""
    player = puzzle.get("player", "A champion")
    opponent = puzzle.get("opponent", "a rival")
    event = puzzle.get("event", "a big match")
    year = puzzle.get("year", "")
    hook = "One move changes everything."
    setup = f"{player} faces {opponent} at {event} {year}. The stakes are huge.".strip()
    tension = "The position looks calm, but danger is hiding."
    reveal = "Then a brilliant strike lands and the attack becomes unstoppable."
    lesson = "Timing turns pressure into victory."
    cta = "Follow Knightify Chess for daily moments."
    full_script = " ".join([hook, setup, tension, reveal, lesson, cta])
    return {
        "hook": hook,
        "setup": setup,
        "tension": tension,
        "reveal": reveal,
        "lesson": lesson,
        "cta": cta,
        "full_script": full_script,
        "title": f"{player} brilliant finish"[:60],
        "description": f"{player} finds a stunning idea against {opponent}. A quick chess story you can learn from.",
        "tags": ["chess", str(player).lower().split()[0], "chessshorts", "tactics", "grandmaster"],
        "scenes": [
            {"time": 0.0, "section": "hook", "text": hook, "visual_prompt": "Vertical 9:16 dramatic chess opening shot, clear board, high contrast.", "on_screen_text": "One move"},
            {"time": 3.0, "section": "setup", "text": setup, "visual_prompt": "Establish players and event with clean board framing and subtle push-in.", "on_screen_text": "High stakes"},
            {"time": 10.0, "section": "tension", "text": tension, "visual_prompt": "Suspenseful close framing on critical pieces and king safety.", "on_screen_text": "Tension rises"},
            {"time": 15.0, "section": "reveal", "text": reveal, "visual_prompt": "Highlight decisive move with clear glow and smooth transition.", "on_screen_text": "Brilliant strike"},
            {"time": 23.0, "section": "lesson", "text": lesson, "visual_prompt": "Show final position clearly with calm professional finish.", "on_screen_text": "Key lesson"},
            {"time": 28.0, "section": "cta", "text": cta, "visual_prompt": "Clean branded outro with readable board and subtle motion.", "on_screen_text": "Follow"},
        ],
    }


def _normalize_script(script_data: Dict[str, Any], puzzle: Dict[str, Any]) -> Dict[str, Any]:
    """Fill missing fields and keep backward-compatible keys."""
    fallback = _fallback_script(puzzle)
    out = dict(fallback)
    if isinstance(script_data, dict):
        out.update({k: v for k, v in script_data.items() if v not in (None, "")})

    # Ensure required keys exist
    for key in ["hook", "setup", "tension", "reveal", "lesson", "cta", "full_script", "title", "description", "tags", "scenes"]:
        if key not in out or out[key] in (None, ""):
            out[key] = fallback[key]

    # Normalize types
    if not isinstance(out.get("tags"), list):
        out["tags"] = fallback["tags"]
    if not isinstance(out.get("scenes"), list) or len(out.get("scenes", [])) == 0:
        out["scenes"] = fallback["scenes"]

    # Keep CTA on-brand if model drifted
    cta = str(out.get("cta", "")).strip()
    if "knightify" not in cta.lower():
        out["cta"] = fallback["cta"]

    # Rebuild full_script if missing
    if not str(out.get("full_script", "")).strip():
        out["full_script"] = " ".join([
            str(out.get("hook", "")).strip(),
            str(out.get("setup", "")).strip(),
            str(out.get("tension", "")).strip(),
            str(out.get("reveal", "")).strip(),
            str(out.get("lesson", "")).strip(),
            str(out.get("cta", "")).strip(),
        ]).strip()

    # Keep title sane length
    out["title"] = str(out.get("title", fallback["title"]))[:60]
    return out


def generate_script(puzzle: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate a YouTube Shorts story script based on the provided game data.
    Returns backward-compatible fields plus optional structured scenes.
    """
    logger.info("Generating script for champion game.")

    prompt = _build_narration_prompt(puzzle)
    try:
        response = _get_client().chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You write accurate, natural chess narration for short-form video. Output valid JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=900,
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response received from Groq API.")

        script_data = json.loads(content)
        normalized = _normalize_script(script_data, puzzle)
        logger.info("Script generated with %d scenes.", len(normalized.get("scenes", [])))
        return normalized

    except Exception as e:
        logger.error(f"Error generating script: {e}. Using fallback script.")
        return _fallback_script(puzzle)
