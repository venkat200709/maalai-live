import { type Choices, type Reading, readMeter, Unreadable } from "@maalai/home";

export type Asked = { number: number; file: Blob; choices: Choices; zone: string };
export type Told = { reading: Reading } | { problem: string };

const MOST = 200_000_000;

async function* textOf(file: Blob): AsyncGenerator<string> {
  const [first = 0, second = 0] = new Uint8Array(await file.slice(0, 2).arrayBuffer());
  if (first === 0x50 && second === 0x4b)
    throw new Unreadable("This is a zip or Excel file. Save the table in it as CSV, then open that.");
  const wide = first === 0xff && second === 0xfe;
  const decoder = new TextDecoder(wide ? "utf-16le" : "utf-8");
  const reader = file.stream().getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    yield decoder.decode(value, { stream: true });
  }
  yield decoder.decode();
}

async function answer({ file, choices, zone }: Asked): Promise<Told> {
  try {
    if (file.size > MOST) throw new Unreadable("This file is larger than 200 MB. Take a shorter time.");
    return { reading: await readMeter(textOf(file), choices, zone) };
  } catch (error) {
    if (error instanceof Unreadable) return { problem: error.message };
    return { problem: "We could not read this file." };
  }
}

self.onmessage = async ({ data }: MessageEvent<Asked>) =>
  self.postMessage({ ...(await answer(data)), number: data.number });
self.postMessage({ number: 0 });
