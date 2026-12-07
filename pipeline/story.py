import os
import time
import json
import logging
from pipeline.puzzle import fetch_champion_game
from pipeline.script import generate_script
from pipeline.voice import generate_voice
from pipeline.board import generate_frames
from pipeline.video import combine_video
from pipeline.thumbnail import generate_thumbnail
from database.db import mark_content_used

logger = logging.getLogger(__name__)

async def generate_story(output_base_dir="outputs", allow_fallback=True):
    """MASTER ENDPOINT logic: runs full story pipeline in order."""
    logger.info("Starting Story generation...")
    timestamp = int(time.time())
    output_dir = os.path.join(output_base_dir, f"story_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. GET puzzle (champion game)
    from database.db import get_last_champion
    last_champ = await get_last_champion()
    
    rotation = [
        "Magnus Carlsen",
        "Hikaru Nakamura",
        "Praggnanandhaa R",
        "Alireza Firouzja",
        "Fabiano Caruana",
        "Gukesh D",
        "Viswanathan Anand",
    ]
    
    target_champ = rotation[0]
    if last_champ in rotation:
        next_idx = (rotation.index(last_champ) + 1) % len(rotation)
        target_champ = rotation[next_idx]
        
    puzzle_data = await fetch_champion_game(target_player=target_champ, allow_fallback=allow_fallback)
    
    # 2. Generate script
    script_data = generate_script(puzzle_data)
    
    # 3. Generate voice (returns path and word boundaries)
    full_text = script_data.get("full_script", "")
    if not full_text:
        text_parts = [
            script_data.get("hook", ""),
            script_data.get("setup", ""),
            script_data.get("tension", ""),
            script_data.get("reveal", ""),
            script_data.get("lesson", ""),
            script_data.get("cta", "")
        ]
        full_text = " ".join([str(p) for p in text_parts if p]).strip()

    # Keep narration clean for TTS (remove accidental markers/newlines)
    full_text = " ".join(str(full_text).replace("\n", " ").split())
    # Add subtle pause cues between sections for more natural delivery
    section_parts = [str(script_data.get(k, "")).strip() for k in ["hook", "setup", "tension", "reveal", "lesson", "cta"]]
    section_parts = [p for p in section_parts if p]
    if section_parts and len(full_text.split()) <= 95:
        full_text = " ... ".join(section_parts)

    voice_path, word_boundaries = await generate_voice(full_text)

    # Enforce ~30s target for Shorts story format (keeps voice + visuals aligned)
    target_voice_seconds = 26.5
    voice_duration = float(word_boundaries[-1]["end"]) if word_boundaries else 0.0
    if voice_duration > target_voice_seconds:
        words = full_text.split()
        if len(words) > 70:
            trimmed_words = words[: max(55, int(len(words) * (target_voice_seconds / max(voice_duration, 0.1))))]
            trimmed_text = " ".join(trimmed_words).strip()
            if trimmed_text and trimmed_text != full_text:
                logger.info("Trimming story narration from %.2fs to target ~%.2fs", voice_duration, target_voice_seconds)
                full_text = trimmed_text
                voice_path, word_boundaries = await generate_voice(full_text)
    
    script_path = os.path.join(output_dir, "script.json")
    with open(script_path, "w") as f:
        json.dump({
            "puzzle": puzzle_data, 
            "script": script_data,
            "word_boundaries": word_boundaries
        }, f, indent=4)
        
    # Move voice file to our directory
    new_voice_path = os.path.join(output_dir, "voice.mp3")
    if os.path.exists(voice_path):
        import shutil
        shutil.move(voice_path, new_voice_path)
    
    # 4. Generate board frames (with 2.0s offset word boundaries and story metadata)
    fen = puzzle_data.get("fen", "")
    moves = puzzle_data.get("moves", [])
    
    voice_start_offset = 2.0
    offset_word_boundaries = [
        {
            "word": wb["word"],
            "start": wb["start"] + voice_start_offset,
            "end": wb["end"] + voice_start_offset
        }
        for wb in word_boundaries
    ]
    
    frames_result = generate_frames(
        fen, moves,
        player=puzzle_data.get('player', 'Player'),
        opponent=puzzle_data.get('opponent', 'Opponent'),
        event=puzzle_data.get('event', 'Event'),
        year=str(puzzle_data.get('year', '2023')),
        section_times=offset_word_boundaries,
        cta_text=script_data.get("cta", "Follow Knightify Chess for daily moments"),
        output_dir=output_dir,
        scenes=script_data.get("scenes", [])
    )
    frames_paths = frames_result["frames"]
    move_timestamps = frames_result["move_timestamps"]
    
    frames_dir = os.path.join(output_dir, "frames")
    
    # 5. Combine video (voice starts after a short visual hook)
    video_output_path = os.path.join(output_dir, "final.mp4")
    final_video = combine_video(
        script_path,
        new_voice_path,
        frames_dir,
        video_output_path,
        move_timestamps=move_timestamps,
        voice_delay=voice_start_offset,
        target_duration=30.0,
    )
    
    # 6. Generate thumbnail
    title = script_data.get("title", f"{puzzle_data.get('player')} Brilliancy")
    rating = puzzle_data.get("rating", 2800)
    thumb_output_path = os.path.join(output_dir, "thumbnail.png")
    final_thumb = generate_thumbnail(
        fen, 
        puzzle_data.get('player', 'Unknown'), 
        puzzle_data.get('opponent', 'Unknown'), 
        puzzle_data.get('event', 'Event'), 
        str(puzzle_data.get('year', '2023')), 
        puzzle_data.get('tactic', 'Tactic'), 
        thumb_output_path
    )
    
    # Mark used in our new format-aware DB
    hook = script_data.get("hook", "")
    await mark_content_used(fen, player=puzzle_data.get('player'), event=puzzle_data.get('event'), hook=hook, format="story")
    
    return {
        "video_path": final_video,
        "thumbnail_path": final_thumb,
        "title": title,
        "description": script_data.get("description", ""),
        "tags": script_data.get("tags", []),
        "hashtags": script_data.get("hashtags", []),
        "script": script_data
    }
