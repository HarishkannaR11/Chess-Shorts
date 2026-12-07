import chess

def ok(name, fen, moves):
    b=chess.Board(fen)
    for m in moves:
        mv=chess.Move.from_uci(m)
        if mv not in b.legal_moves:
            print('BAD', name, m)
            return False
        b.push(mv)
    print('OK', name)
    return True

ok("Kings Gambit", "rnbqkbnr/pppp1ppp/8/4p3/4PP2/8/PPPP2PP/RNBQKBNR b KQkq - 0 2", ["e5f4","g1f3","g7g5","h2h4","g5g4","f3e5"])
ok("Evans Gambit", "r1bqk1nr/pppp1ppp/2n5/2b1p3/1PB1P3/5N2/P1PP1PPP/RNBQK2R b KQkq - 0 4", ["c5b4","c2c3","b4a5","e1g1"])
ok("Queens Gambit", "rnbqkbnr/ppp1pppp/8/3p4/2PP4/8/PP2PPPP/RNBQKBNR b KQkq - 0 2", ["d5c4","e2e3","g8f6","f1c4"])
ok("Smith Morra", "rnbqkbnr/pp1ppppp/8/2p5/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 2", ["c5d4","c2c3","d4c3","b1c3"])
ok("Danish Gambit", "rnbqkbnr/pppp1ppp/8/4p3/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 2", ["e5d4","c2c3","d4c3","f1c4"])
ok("Vienna Gambit", "rnbqkbnr/pppp1ppp/8/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR b KQkq - 0 2", ["d7d5","f4e5","d5d4"])
ok("Benko Gambit", "rnbqkb1r/p2ppppp/5n2/1ppP4/2P5/8/PP2PPPP/RNBQKBNR w KQkq - 0 4", ["c4b5","a7a6","b5a6"])
ok("Budapest Gambit", "rnbqkb1r/pppp1ppp/5n2/4p3/2PP4/8/PP2PPPP/RNBQKBNR b KQkq - 0 2", ["e5d4","f2f4","d4d3"])
