import os
import random
import logging
import time
import json
import httpx
import subprocess
import textwrap
import asyncio
from database.db import is_fen_used, is_hook_used_recently, mark_content_used, get_local_puzzle
from pipeline.board import generate_flash_frames
from pipeline.voice import generate_voice
from pipeline.ssl_context import get_ssl_context

logger = logging.getLogger(__name__)

FLASH_HOOKS = [
    "Can YOU find it? 🤔",
    "99% miss this move",
    "Spot the winning move!",
    "Only geniuses see this",
    "White to move. Find it.",
    "This move wins everything",
    "The ONLY move that works",
    "Puzzle rating: {rating}. Solve it!",
    "Even GMs struggle with this",
    "Find the move in 3 seconds",
    "What would Magnus play here?",
    "This wins instantly. See it?",
    "One move changes everything",
    "The move nobody expects",
    "Chess IQ test: find the move"
]

def run_cmd(cmd: list):
    logger.info(f"Running FFmpeg command: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"FFmpeg failed: {result.stderr}")
        raise RuntimeError(f"FFmpeg command failed: {result.stderr}")

GAMBIT_PUZZLES = [
    {'game': {'pgn': 'e4 e5 f4 exf4 Nf3 g5 h4 g4 Ne5 d6'}, 'puzzle': {'id': 'gambit_kings_01', 'rating': 1650, 'themes': ['gambit', 'attack', 'opening'], 'solution': ['e5g4', 'f7f5', 'g4f2']}},
    {'game': {'pgn': 'e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 exd4 O-O dxc3'}, 'puzzle': {'id': 'gambit_evans_01', 'rating': 1720, 'themes': ['gambit', 'attack', 'opening'], 'solution': ['d1b3', 'd8f6', 'e4e5', 'f6f5']}},
    {'game': {'pgn': 'd4 d5 c4 dxc4 e3 Nf6 Bxc4 e6 Nf3 c5 O-O a6 Qe2 b5'}, 'puzzle': {'id': 'gambit_qga_01', 'rating': 1600, 'themes': ['gambit', 'tactics', 'opening'], 'solution': ['c4b5', 'a6b5', 'e2b5', 'c8d7']}},
    {'game': {'pgn': 'e4 c5 d4 cxd4 c3 dxc3 Nxc3 Nc6 Nf3 e6 Bc4 a6 O-O Qc7 Qe2 Nf6'}, 'puzzle': {'id': 'gambit_smith_morra_01', 'rating': 1700, 'themes': ['gambit', 'attack', 'opening'], 'solution': ['e4e5', 'c6e5', 'f3e5']}},
    {'game': {'pgn': 'e4 e5 d4 exd4 c3 dxc3 Nxc3 Bb4 Bc4 Nf6 e5'}, 'puzzle': {'id': 'gambit_danish_01', 'rating': 1680, 'themes': ['gambit', 'tactics', 'opening'], 'solution': ['f6e4', 'd1g4', 'e4c3']}},
    {'game': {'pgn': 'e4 e5 Nc3 Nf6 f4 d5 fxe5 Nxe4 Qf3 Nc6 Bb5 Nxc3 dxc3'}, 'puzzle': {'id': 'gambit_vienna_01', 'rating': 1620, 'themes': ['gambit', 'opening', 'advantage'], 'solution': ['a7a6', 'b5c6', 'b7c6']}},
    {'game': {'pgn': 'd4 Nf6 c4 e5 dxe5 Ng4 Bf4 Nc6 Nf3 Bb4+ Nbd2 Qe7 a3'}, 'puzzle': {'id': 'gambit_budapest_01', 'rating': 1750, 'themes': ['gambit', 'tactics', 'opening'], 'solution': ['g4e5', 'a3b4', 'e5f3']}},
    {'game': {'pgn': 'd4 Nf6 c4 c5 d5 b5 cxb5 a6 bxa6 Bxa6 Nc3 d6 e4 Bxf1 Kxf1 g6 Nf3'}, 'puzzle': {'id': 'gambit_benko_01', 'rating': 1550, 'themes': ['gambit', 'queenside', 'opening'], 'solution': ['f8g7', 'g2g3', 'e8g8']}},
    {'game': {'pgn': 'e4 e5 Nf3 Nc6 d4 exd4 Bc4 Bc5 c3 Nf6 e5 d5'}, 'puzzle': {'id': 'gambit_scotch_01', 'rating': 1780, 'themes': ['gambit', 'attack', 'opening'], 'solution': ['e5f6', 'd5c4', 'f6g7']}},
    {'game': {'pgn': 'e4 e5 Nf3 f5 exf5 e4 Ne5 Nf6 d3'}, 'puzzle': {'id': 'gambit_latvian_01', 'rating': 1690, 'themes': ['gambit', 'attack', 'romantic'], 'solution': ['d8e7', 'd3e4', 'e7e5']}},
]


def _puzzle_from_game_moves(game_pgn: str, solution_moves: list[str], rating: int = 1500, themes: list[str] | None = None, pid: str = "local"):
    return {
        "game": {"pgn": game_pgn},
        "puzzle": {"id": pid, "rating": rating, "themes": themes or ["tactics"], "solution": solution_moves},
    }


async def fetch_unique_flash_puzzle():
    # Prefer gambit-themed puzzles occasionally for variety (and when requested content type is sparse)
    prefer_gambit = random.random() < 0.35
    if prefer_gambit:
        random.shuffle(GAMBIT_PUZZLES)
        for gp in GAMBIT_PUZZLES:
            if not await is_fen_used(gp["game"]["pgn"]):
                logger.info(f"Using built-in gambit puzzle {gp['puzzle']['id']}")
                return gp

    local_p = await get_local_puzzle(1300, 2300)
    if local_p:
        logger.info(f"Using local puzzle {local_p['puzzle']['id']} (rating {local_p['puzzle']['rating']})")
        return local_p
        
    async with httpx.AsyncClient(verify=get_ssl_context()) as client:
        for attempt in range(40):
            try:
                resp = await client.get("https://lichess.org/api/puzzle/next")
                if resp.status_code == 429:
                    logger.warning("Lichess rate limit hit. Sleeping...")
                    await asyncio.sleep(5)
                    continue
                    
                resp.raise_for_status()
                data = resp.json()
                
                game = data.get("game", {})
                puzzle = data.get("puzzle", {})
                pgn = game.get("pgn", "")
                rating = puzzle.get("rating", 1500)
                
                if not (1300 <= rating <= 2300):
                    logger.info(f"Puzzle rating {rating} outside 1300-2300, retrying...")
                    await asyncio.sleep(0.5)
                    continue
                    
                if await is_fen_used(pgn):
                    logger.info("Puzzle already used, retrying...")
                    await asyncio.sleep(0.5)
                    continue
                    
                return data
            except Exception as e:
                logger.error(f"Failed to fetch puzzle: {e}")
                await asyncio.sleep(2)

        # Last-resort fallback: built-in gambit puzzles (still check uniqueness)
        random.shuffle(GAMBIT_PUZZLES)
        for gp in GAMBIT_PUZZLES:
            if not await is_fen_used(gp["game"]["pgn"]):
                logger.warning(f"Falling back to built-in gambit puzzle {gp['puzzle']['id']}")
                return gp
                
        raise ValueError("Failed to find a unique, suitable puzzle for Flash after 40 tries.")

async def generate_flash(output_base_dir="outputs"):
    logger.info("Starting Flash generation...")
    timestamp = int(time.time())
    output_dir = os.path.join(output_base_dir, f"flash_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. Fetch puzzle
    puzzle_data = await fetch_unique_flash_puzzle()
    rating = puzzle_data["puzzle"]["rating"]
    pgn = puzzle_data["game"]["pgn"]
    
    # 2. Pick hook
    hook_template = random.choice(FLASH_HOOKS)
    for _ in range(10):
        if not await is_hook_used_recently(hook_template):
            break
        hook_template = random.choice(FLASH_HOOKS)
        
    hook_text = hook_template.format(rating=rating)
    
    # 3. Generate board frames
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    # Lichess puzzle API "pgn" field is actually just a space separated move list, wait!
    # Ah, the `pgn` is actually space-separated moves from start pos.
    # Actually wait, `initialPly` tells us how many moves to skip to reach puzzle start.
    # And `puzzle["solution"]` is the actual solution moves.
    # Let's just use the logic from puzzle.py to get the fen and solution moves.
    pgn_str = puzzle_data["game"]["pgn"]
    import chess
    if "/" in pgn_str:
        b = chess.Board(pgn_str)
    else:
        moves = pgn_str.split()
        b = chess.Board()
        for m in moves:
            b.push_san(m)
    fen = b.fen()
    sol_moves = puzzle_data["puzzle"]["solution"]
    
    frames_dir = os.path.join(output_dir, "frames")

    # Voiceover for flash (short, engaging, educational)
    theme = (puzzle_data.get("puzzle", {}).get("themes") or ["tactic"])[0].replace("-", " ")
    flash_script = f"{hook_text}. Rating {rating}. Look closely. This {theme} can decide the game. Can you find the best move?"
    voice_path = os.path.join(output_dir, "voice.mp3")
    word_boundaries = []
    try:
        raw_voice, word_boundaries = await generate_voice(flash_script)
        if os.path.exists(raw_voice):
            import shutil
            shutil.move(raw_voice, voice_path)
    except Exception as e:
        logger.warning(f"Flash voice generation failed, continuing without voice: {e}")
        voice_path = ""

    frames_result = generate_flash_frames(
        fen, sol_moves, 
        rating=rating, 
        themes=puzzle_data.get("puzzle", {}).get("themes", []),
        cta_text="Can you solve it? Follow Knightify Chess for more!",
        output_dir=output_dir
    )
    frame_paths = frames_result["frames"]
    move_timestamps = frames_result["move_timestamps"]
    
    # 4. Generate video
    video_path = os.path.join(output_dir, "final.mp4")
    
    from pipeline.assets_setup import get_random_track
    bg_music = get_random_track("flash")
        
    frames_pattern = os.path.join(frames_dir, "frame_%04d.png")
        
    silent_video = os.path.join(output_dir, "silent.mp4")
    
    cmd1 = [
        "ffmpeg", "-y",
        "-framerate", "30",
        "-i", frames_pattern,
        "-c:v", "libx264",
        "-preset", "slow",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        silent_video
    ]
    run_cmd(cmd1)
    
    video_with_sfx = os.path.join(output_dir, "video_with_sfx.mp4")
    if move_timestamps:
        inputs = ["ffmpeg", "-y", "-i", silent_video]
        filter_parts = []
        mix_labels = []
        
        for i, move in enumerate(move_timestamps):
            delay_ms = int(move["time"] * 1000)
            sound_file = "capture.mp3" if move.get("is_capture") else "move.mp3"
            sound_path = os.path.join("assets", "sounds", sound_file)
            
            if not os.path.exists(sound_path):
                alt_path = sound_path.replace(".mp3", ".wav")
                if os.path.exists(alt_path):
                    sound_path = alt_path
            
            if os.path.exists(sound_path):
                inputs.extend(["-i", sound_path])
                filter_parts.append(f"[{i+1}:a]adelay={delay_ms}|{delay_ms},volume=0.8[s{i}]")
                mix_labels.append(f"[s{i}]")
                
        if filter_parts:
            n_sounds = len(mix_labels)
            mix_labels_str = "".join(mix_labels)
            filter_parts.append(f"{mix_labels_str}amix=inputs={n_sounds}:duration=longest[sfx]")
            filter_complex = ";".join(filter_parts)
            
            inputs.extend([
                "-filter_complex", filter_complex,
                "-map", "0:v", "-map", "[sfx]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                video_with_sfx
            ])
            run_cmd(inputs)
        else:
            import shutil
            shutil.copy(silent_video, video_with_sfx)
    else:
        import shutil
        shutil.copy(silent_video, video_with_sfx)

    # Mix voiceover (if available) with SFX before background music
    video_with_voice = os.path.join(output_dir, "video_with_voice.mp4")
    from pipeline.audio_check import verify_audio
    has_sfx = verify_audio(video_with_sfx).get("has_audio")
    if voice_path and os.path.exists(voice_path):
        cmdv = ["ffmpeg", "-y", "-i", video_with_sfx, "-i", voice_path]
        if has_sfx:
            cmdv.extend([
                "-filter_complex",
                "[0:a]volume=0.35[sfx];[1:a]adelay=500|500,volume=1.0[voice];[sfx][voice]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", video_with_voice
            ])
        else:
            cmdv.extend([
                "-filter_complex", "[1:a]adelay=500|500,volume=1.0[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", video_with_voice
            ])
        run_cmd(cmdv)
    else:
        import shutil
        shutil.copy(video_with_sfx, video_with_voice)
    
    if bg_music:
        from pipeline.video import normalize_music_file, get_video_duration
        normalized = normalize_music_file(bg_music)
        if normalized:
            has_sfx = verify_audio(video_with_voice).get("has_audio")
            duration = get_video_duration(video_with_voice)
            
            cmd2 = [
                "ffmpeg", "-y",
                "-i", video_with_voice,
                "-stream_loop", "-1", "-i", normalized
            ]
            
            if has_sfx:
                cmd2.extend([
                    "-filter_complex", f"[0:a]volume=1.0[sfx];[1:a]volume=0.14,afade=t=in:st=0:d=0.5,afade=t=out:st={max(0,duration-1)}:d=1.0,atrim=duration={duration}[music];[sfx][music]amix=inputs=2:duration=first,loudnorm=I=-14:LRA=11:TP=-1.5[aout]",
                    "-map", "0:v", "-map", "[aout]"
                ])
            else:
                cmd2.extend([
                    "-filter_complex", f"[1:a]volume=0.14,afade=t=in:st=0:d=0.5,afade=t=out:st={max(0,duration-1)}:d=1.0,atrim=duration={duration},loudnorm=I=-14:LRA=11:TP=-1.5[aout]",
                    "-map", "0:v", "-map", "[aout]"
                ])
                
            cmd2.extend([
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-ac", "2",
                "-t", str(duration),
                video_path
            ])
            run_cmd(cmd2)
        else:
            import shutil
            shutil.copy(video_with_voice, video_path)
    else:
        import shutil
        shutil.copy(video_with_voice, video_path)
    
    # 5. Thumbnail
    thumb_path = os.path.join(output_dir, "thumbnail.png")
    first_frame = os.path.join(frames_dir, "frame_0000.png")
    if os.path.exists(first_frame):
        import shutil
        shutil.copy(first_frame, thumb_path)
        
    # Mark used
    await mark_content_used(pgn, hook=hook_text, format="flash")
    
    script_path = os.path.join(output_dir, "script.json")
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump({"hook": hook_text, "rating": rating}, f)
        
    return {
        "video_path": video_path,
        "thumbnail_path": thumb_path,
        "title": f"Can you find the winning move? (Rating: {rating})",
        "hook": hook_text
    }
