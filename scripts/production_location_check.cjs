const endpoint = "https://pricepath-india-web.vercel.app/api/ask";
const questions = [
  {
    name: "Hyderabad tomato",
    body: {
      item: null,
      location: { state: "Telangana", district: "Hyderabad" },
      question: "What is today's tomato price?",
    },
  },
  {
    name: "Bengaluru onion",
    body: {
      item: null,
      location: { state: "Karnataka", district: "Bengaluru" },
      question: "What is today's onion price?",
    },
  },
  {
    name: "Bengaluru tomato",
    body: {
      item: null,
      location: { state: "Karnataka", district: "Bengaluru" },
      question: "What is today's tomato price?",
    },
  },
];

(async () => {
  for (const entry of questions) {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "cache-control": "no-cache",
      },
      body: JSON.stringify(entry.body),
    });
    const result = await response.json();
    console.log(JSON.stringify({
      question: entry.name,
      httpStatus: response.status,
      mode: result.mode,
      aiAvailable: result.aiAvailable,
      model: result.model,
      answer: result.answer || result.explanation,
      evidence: result.evidence,
      sources: result.sources,
    }, null, 2));
  }
})().catch((error) => {
  console.error(error.name, error.message);
  process.exitCode = 1;
});
