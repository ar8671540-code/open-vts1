"""Bounded educational TCP/UDP lab; local loopback only, no external hosts.
Python 3.10+; fictional telemetry and deterministic delivery model.
Not a production server, device emulator, performance benchmark, or TCP implementation.
"""
import argparse
import csv
import json
import platform
import socket
import struct
from pathlib import Path

HOST = "127.0.0.1"
PAYLOADS = (b"GPS-A", b"GPS-B")
FRAMES = b"".join(struct.pack(">H", len(p)) + p for p in PAYLOADS)
GENERATED = {seq: (seq-1)*10 for seq in range(1,6)}
PHYSICAL_ARRIVALS = [(1,1),(21,3),(31,4),(36,2),(41,5)]
# These timestamps are assigned, not observed or computed by TCP.
POLICIES = ("ordered_gate", "udp_no_retry", "udp_selective_retry")

def recv_exact(sock, n):
    data = bytearray()
    while len(data) < n:
        part = sock.recv(n-len(data))
        if not part:
            raise EOFError("unexpected end of stream")
        data.extend(part)
    return bytes(data)

def decode_frames(wire):
    messages = []
    while wire:
        if len(wire)<2:
            raise ValueError("short header")
        n=struct.unpack(">H",wire[:2])[0]
        if n == 0 or n > 32 or len(wire)<2+n:
            raise ValueError("invalid or truncated frame")
        messages.append(wire[2:2+n].decode("ascii"))
        wire=wire[2+n:]
    return messages

def loopback():
    """One connection, 14 data bytes; two UDP datagrams, 10 bytes.
    Fixed local addresses, ephemeral ports, 2 s timeout; no throughput timing.
    Deliberately restrict TCP reads rather than claim natural segmentation.
    """
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.settimeout(2)
        listener.bind((HOST,0))
        listener.listen(1)
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(listener.getsockname())
            server,_=listener.accept()
            with server:
                server.settimeout(2)
                client.sendall(FRAMES)
                first=recv_exact(server,3)
                rest=recv_exact(server,len(FRAMES)-3)
                client.shutdown(socket.SHUT_WR)
                assert server.recv(1)==b""
                messages=decode_frames(first+rest)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as rx, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tx:
        rx.settimeout(2);tx.settimeout(2)
        rx.bind((HOST,0))
        for p in PAYLOADS:
            tx.sendto(p,rx.getsockname())
        d1,_=rx.recvfrom(32)
        d2,_=rx.recvfrom(32)
    return dict(tcp_total_bytes=len(FRAMES),tcp_read_group_bytes=[len(first),len(rest)],
                tcp_decoded=messages,udp_receive_sizes=[len(d1),len(d2)],
                udp_decoded=[d1.decode("ascii"),d2.decode("ascii")])

def model(policy):
    if policy not in POLICIES:
        raise ValueError("unknown policy")
    arrivals=PHYSICAL_ARRIVALS if policy!="udp_no_retry" else [(t,s) for t,s in PHYSICAL_ARRIVALS if s!=2]
    seen=set()
    pending=set()
    next_seq=1
    latest=0
    output=[]
    for t,seq in arrivals:
        if policy=="ordered_gate":
            pending.add(seq)
            deliver=[]
            while next_seq in pending:
                pending.remove(next_seq)
                deliver.append(next_seq)
                next_seq+=1
        else:
            deliver=[seq]
        for s in deliver:
            if s in seen:
                continue
            seen.add(s)
            latest=max(latest,s)
            output.append(dict(policy=policy,t_s=t,delivered_seq=s,generated_s=GENERATED[s],
                               delivery_delay_s=t-GENERATED[s],latest_seq=latest,unique_history=len(seen)))
    return output

def summary(rows):
    ids={r["delivered_seq"] for r in rows}
    return dict(delivery_order=[r["delivered_seq"] for r in rows],unique_history=len(ids),
                missing=sorted(set(GENERATED)-ids),latest=rows[-1]["latest_seq"],
                max_delivery_delay_s=max(r["delivery_delay_s"] for r in rows),
                seq3_visible_s=next(r["t_s"] for r in rows if r["delivered_seq"]==3))
    
def overhead(payload_bytes=100,devices=1000,interval_s=10):
    """Forward IP bytes ONLY; one report per packet/segment, no options or retries."""
    if min(payload_bytes,devices,interval_s)<=0:
        raise ValueError("positive inputs required")
    reports=devices*86400/interval_s
    return {"payload_bytes":payload_bytes,"devices":devices,"interval_s":interval_s,
            "reports_per_day":reports,"tcp_forward_bytes":reports*(payload_bytes+20+20),
            "udp_forward_bytes":reports*(payload_bytes+20+8),
            "difference_bytes":reports*12}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True,help="new results directory")
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    actual=loopback()
    trace=[r for policy in POLICIES for r in model(policy)]
    with (args.out/"delivery-trace.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(trace[0]));w.writeheader();w.writerows(trace)
    report=dict(environment={"python":platform.python_version(),"system":platform.system(),"machine":platform.machine(),
                             "network":"IPv4 loopback only; no imposed loss, timing, or external traffic"},
                loopback=actual,virtual_model={policy:summary(model(policy)) for policy in POLICIES},
                header_model=overhead())
    (args.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
