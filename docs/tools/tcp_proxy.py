"""Tiny TCP forwarder used to reach a Minikube NodePort from the Windows host.

kubectl port-forward and `minikube service --url` kept dropping the Streamlit
websocket on the overloaded 8 GB laptop, so the screenshot of the cluster's
Streamlit was taken through this forwarder instead:

    docker run -d --rm --name p5-k8s-proxy --network p5 -p 127.0.0.1:18501:18501 ^
        -v "D:\\Mlops project 5\\docs\\tools:/t:ro" python:3.12-slim ^
        python /t/tcp_proxy.py 18501 192.168.58.2 30851

(192.168.58.2 = `minikube -p p5 ip`, 30851 = NodePort of service p5-streamlit.)
"""
import asyncio
import sys

LISTEN_PORT, TARGET_HOST, TARGET_PORT = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        writer.close()


async def handle(client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
    try:
        target_r, target_w = await asyncio.open_connection(TARGET_HOST, TARGET_PORT)
    except OSError as e:
        print("connect failed:", e, flush=True)
        client_w.close()
        return
    await asyncio.gather(pipe(client_r, target_w), pipe(target_r, client_w))


async def main() -> None:
    server = await asyncio.start_server(handle, "0.0.0.0", LISTEN_PORT)
    print(f"forwarding :{LISTEN_PORT} -> {TARGET_HOST}:{TARGET_PORT}", flush=True)
    async with server:
        await server.serve_forever()


asyncio.run(main())
