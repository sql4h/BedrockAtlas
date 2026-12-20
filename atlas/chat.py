"""Sending chat and packets: what runs when you press Enter in the chat, and the packet sender behind it.

Nothing is sent by this tool. The functions are recognized by what their code does:
  sendChatMessage   signs chat messages or builds a TextPacket and hands it to the packet sender
  _sendChatMessage  the Enter key: text that starts with / goes to the commands, the rest to sendChatMessage
"""
from collections import Counter

from capstone.x86 import X86_OP_IMM, X86_OP_MEM

SIGN = "Social::ManagedChat::ManagedChatClient::signMessageAsync"


def steps(im, f, marks=()):
    """[(kind, value)] in code order: ("call", function), ("virtual", table offset), ("mark", address), ("compare", byte)."""
    out, last = [], None
    for i in im.ins(f, im.size(f)):
        o = i.operands
        if i.mnemonic == "mov" and o[1].type == X86_OP_MEM and o[1].size == 8 and o[1].mem.base and i.reg_name(o[1].mem.base) not in ("rip", "rsp", "rbp"):
            last = o[1].mem.disp
        elif i.mnemonic == "lea" and o[1].mem.base and i.reg_name(o[1].mem.base) == "rip":
            t = i.address + i.size + o[1].mem.disp
            if t in marks:
                out.append(("mark", t))
        elif i.mnemonic == "cmp" and o[0].size == 1 and o[1].type == X86_OP_IMM:
            out.append(("compare", o[1].imm))
        elif i.mnemonic == "call":
            out.append(("call", o[0].imm) if o[0].type == X86_OP_IMM else ("virtual", last))
            last = None
    return out


def callers(im, f):
    return {im.root(x) for x in im.calls_to(f)} - {None}


def leads(im, f, wanted, depth=3):
    """True when f calls one of the wanted functions, directly or through a few others."""
    if f in wanted:
        return True
    return depth > 0 and any(k == "call" and im.is_code(v) and leads(im, v, wanted, depth - 1) for k, v in set(steps(im, f)))


def layout(im, rows):
    """{} when this build sends chat another way."""
    sign = next((r["rva"] for r in rows if r["name"] == SIGN and r["status"] == "verified"), None)
    packets = {r["name"]: r["table"] for r in rows if r["kind"] == "packet" and r.get("table")}
    number = lambda v: int(v, 16) if isinstance(v, str) else v
    packets = {n: number(t) for n, t in packets.items()}
    text, command = packets.get("TextPacket"), packets.get("CommandRequestPacket")
    if sign is None or text is None or command is None:
        return {}
    users = {im.root(x) for x in im.lea_to(text)}
    send = [f for f in callers(im, number(sign)) if f in users]
    if len(send) != 1:
        return {}
    s = [x for x in steps(im, send[0], {text}) if x[0] != "compare"]
    at = s.index(("mark", text)) if ("mark", text) in s else 0
    # Right before the packet is thrown away: build it, ask for the sender, send it.
    if at < 3 or [k for k, _ in s[at - 3:at]] != ["call", "virtual", "virtual"]:
        return {}
    create, getter, slot = (v for _, v in s[at - 3:at])
    if not getter or not slot or getter % 8 or slot % 8:
        return {}
    out = {"sendChatMessage": send[0], "createChat": create, "getPacketSender": getter // 8, "send": slot // 8}
    enter = [f for f in callers(im, send[0]) if ("compare", ord("/")) in steps(im, f)]
    if len(enter) == 1:
        out["_sendChatMessage"] = enter[0]
        build = {im.root(x) for x in im.lea_to(command)} - {None}
        run = {v for k, v in steps(im, enter[0]) if k == "call" and v != send[0] and im.size(v) > 500 and leads(im, v, build)}
        if len(run) == 1:
            out["runCommand"] = run.pop()
    out["uses"] = uses(im, packets.values(), getter)
    return out


def uses(im, tables, getter):
    """{table offset called on the sender: number of functions} for functions that build a packet and ask for the sender."""
    marks = set(tables)
    count = Counter()
    for f in {im.root(x) for t in marks for x in im.lea_to(t)} - {None}:
        if im.size(f) > 20000:
            continue
        s = [x for x in steps(im, f, marks) if x[0] != "compare"]
        count.update({b[1] for a, b in zip(s, s[1:]) if a == ("virtual", getter) and b[0] == "virtual" and b[1]})
    return count


def rows(im, known):
    at = layout(im, known)
    if not at:
        return []
    good = at["uses"][8 * at["send"]]
    why = {"_sendChatMessage": ("ChatScreenController", "runs when the chat is sent: text that starts with / goes to the commands, the rest to sendChatMessage"),
           "sendChatMessage": ("ClientInstanceScreenModel", "the only function that both signs chat messages and builds a TextPacket for the packet sender, called by the chat screen"),
           "runCommand": ("ChatScreenController", "the chat screen calls this for text that starts with /, and it leads to the code that builds a CommandRequestPacket. The name is made up"),
           "createChat": ("TextPacket", "builds the packet that sendChatMessage sends")}
    sign = {"_sendChatMessage": "void (ChatScreenController* this)", "sendChatMessage": "bool (ClientInstanceScreenModel* this, const std::string& message)",
            "runCommand": "bool (const std::string& command, ClientInstance reference)",
            "createChat": "TextPacket* (TextPacket* result, const std::string& author, const std::string& message, std::optional<std::string> filtered, const std::string& xuid, const std::string& platformId)"}
    return [{"name": f"{owner}::{n}", "kind": "function", "prototype": sign[n], "rva": at[n], "status": "likely" if n == "createChat" or good < 5 else "verified", "proof": p}
            for n, (owner, p) in why.items() if n in at]


def find(f):
    """Rows for the packet sender from the running game. `f` is the Finder of values.py."""
    im, game, at = f.im, f.game, layout(f.im, f.all)
    u = game.u
    ci = next(iter(f.outer("ClientInstance")), None)
    if not at or ci is None:
        return []
    table = im.table(game.rva(u(ci)))
    get = table[at["getPacketSender"]]
    i = list(im.ins(get, 16))[:2]
    if len(i) < 2 or i[1].mnemonic != "ret" or i[0].mnemonic != "mov" or i[0].operands[1].type != X86_OP_MEM:
        return []
    own = i[0].operands[1].mem.disp
    sender = u(ci + own)
    place = lambda p: next((8 * k for k in range(0x400) if u(p + 8 * k) == sender), None)
    level, player = place(f.client.level), place(f.player)
    ok = level is not None and player is not None
    t = game.rva(u(sender))
    slots = im.table(t)
    n, total = at["uses"][8 * at["send"]], sum(at["uses"].values())
    ok &= n >= 5
    # send looks at which side it is on and passes the packet to sendToServer or to everyone.
    inner = [o.mem.disp for x in im.ins(slots[at["send"]], im.size(slots[at["send"]])) for o in x.operands if o.type == X86_OP_MEM]
    numbers = [x.operands[1].imm for x in im.ins(slots[at["send"]], im.size(slots[at["send"]])) if x.mnemonic == "mov" and x.operands[1].type == X86_OP_IMM]
    server = [k // 8 for k in numbers if at["uses"][k] and k % 8 == 0]
    out = []
    fn = lambda name, rva, tab, slot, good, proof: out.append({"name": name, "kind": "gameplay", "rva": f"0x{rva:X}", "table": f"0x{tab:X}", "slot": slot,
                                                               "status": "verified" if good else "likely", "live": True, "proof": proof})
    why = "ClientInstance, the client Level and the LocalPlayer all hold this same object"
    fn("ClientInstance::getPacketSender", get, game.rva(u(ci)), at["getPacketSender"], ok, "sendChatMessage gets the sender here, and " + why)
    fn("PacketSender::send", slots[at["send"]], t, at["send"], ok and 0x28 in inner, f"used in {n} of {total} places that build a packet and ask for the sender, also by sendChatMessage")
    if len(server) == 1:
        k = server[0]
        fn("PacketSender::sendToServer", slots[k], t, k, ok and at["uses"][8 * k] >= 5, f"send calls this on the client, and {at['uses'][8 * k]} places that build a packet call it directly")
    for owner, o in (("ClientInstance", own), ("Level", level), ("LocalPlayer", player)):
        if o is not None:
            out.append({"name": f"{owner}.packetSender", "kind": "field", "owner": owner, "offset": f"0x{o:X}", "target": "PacketSender",
                        "status": "verified" if ok else "likely", "proof": "ClientInstance::getPacketSender returns it, and " + why})
    return out
