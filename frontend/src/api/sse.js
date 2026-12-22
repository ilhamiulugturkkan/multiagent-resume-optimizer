// Reads a text/event-stream body. EventSource can't send an Authorization header, so the
// stream comes from fetch and is parsed here.
export async function* readEvents(body) {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
        while (true) {
            const { value, done } = await reader.read();
            if (done)
                return;
            // stream: true keeps a character split across chunks; a "\r" at the very end waits for a
            // possible "\n" in the next chunk, so "\r\n" split in two isn't read as two line ends
            buffer = (buffer + decoder.decode(value, { stream: true })).replace(/\r\n|\r(?!$)/g, "\n");
            let end;
            while ((end = buffer.indexOf("\n\n")) >= 0) {
                const block = buffer.slice(0, end);
                buffer = buffer.slice(end + 2);
                const parsed = parseBlock(block);
                if (parsed)
                    yield parsed;
            }
        }
    }
    finally {
        reader.releaseLock();
    }
}
function parseBlock(block) {
    let event = "message", id = null;
    const data = [];
    for (const line of block.split("\n")) {
        if (!line || line.startsWith(":"))
            continue; // ":" lines are keep-alive pings
        const colon = line.indexOf(":");
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
        if (field === "event")
            event = value;
        else if (field === "id")
            id = value;
        else if (field === "data")
            data.push(value);
    }
    return data.length ? { event, id, data: data.join("\n") } : null;
}
