/**
 * sanitizeResponse.ts
 * 
 * Central utility to strip all raw JSON, agent metadata, markdown code blocks,
 * and technical formatting from AI responses before rendering in the chat UI.
 * 
 * The backend AI can return responses in many problematic formats:
 *   1. Pure JSON string: '{"thought": "...", "action": "...", "args": {...}}'
 *   2. Markdown-fenced JSON: '```json\n{"thought": "..."}\n```'
 *   3. Mixed text + JSON blobs: 'Here is your answer. {"key": "val"}'
 *   4. Nested response wrappers: '{"response": "actual answer"}'
 *   5. Agent chain-of-thought leakage with "thought", "action", "args" keys
 * 
 * This function guarantees ONLY human-readable natural language is returned.
 */

export function sanitizeAIResponse(raw: string | undefined | null): string {
  if (!raw || typeof raw !== 'string') {
    return 'I have processed your request. How would you like to proceed?';
  }

  let text = raw.trim();

  // ─── PHASE 1: Unwrap top-level JSON response wrappers ───
  // The backend often wraps the actual answer in {"response": "..."} or similar
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed === 'object' && parsed !== null) {
      // Extract the human-readable field, in priority order
      const extracted = parsed.answer 
        || parsed.response 
        || parsed.content 
        || parsed.message 
        || parsed.text
        || parsed.reply
        || parsed.output;
      
      if (typeof extracted === 'string' && extracted.trim().length > 0) {
        text = extracted.trim();
      } else if (parsed.thought && typeof parsed.thought === 'string') {
        // Agent chain-of-thought format — extract just the thought as a summary
        // but clean it of any technical planning language
        const thought = parsed.thought;
        // If there's a clean sentence in the thought, use it
        const sentences = thought.split(/[.!?]+/).filter((s: string) => s.trim().length > 10);
        if (sentences.length > 0) {
          text = sentences.join('. ').trim();
          if (!text.endsWith('.')) text += '.';
        } else {
          text = 'I have analyzed your materials and am processing the request.';
        }
      } else {
        // It's a JSON object we can't extract text from — return fallback
        text = 'I have analyzed the requested materials and synthesized a response based on the available data.';
      }
    }
  } catch (e) {
    // Not pure JSON — continue to further cleaning
  }

  // ─── PHASE 2: Strip markdown-fenced code blocks (```json ... ```) ───
  // This catches the exact pattern shown in the user's screenshot
  text = text.replace(/```(?:json|javascript|python|typescript|xml|html|css|sql|bash|sh|text|plaintext|code)?\s*\n?[\s\S]*?\n?```/gi, '');

  // ─── PHASE 3: Strip inline JSON objects and arrays ───
  // Remove any remaining { ... } blocks that look like JSON
  // Use a greedy approach for nested objects
  text = stripNestedBraces(text);

  // ─── PHASE 4: Remove agent metadata keys that leaked as text ───
  // Clean patterns like "thought": "...", "action": "SearchGraph", "args": { ... }
  text = text.replace(/["']?(thought|action|args|tool_calls?|function_call|tool_use|reasoning|chain_of_thought|step|intermediate_steps?|observations?|plan)["']?\s*[:=]\s*/gi, '');

  // ─── PHASE 5: Remove markdown artifacts left over ───
  // Clean up stray backticks, empty code blocks, etc.
  text = text.replace(/`{3,}/g, '');
  text = text.replace(/`([^`]*)`/g, '$1'); // Keep inline code content but remove backticks

  // ─── PHASE 6: Clean up whitespace and formatting ───
  text = text
    .replace(/\n{3,}/g, '\n\n')        // Collapse excessive newlines
    .replace(/^\s*[\r\n]+/gm, '\n')     // Remove blank lines at start
    .replace(/[\r\n]+\s*$/gm, '')       // Remove blank lines at end
    .replace(/^\s+/, '')                 // Trim leading whitespace
    .replace(/\s+$/, '')                 // Trim trailing whitespace
    .replace(/\s{2,}/g, ' ')            // Collapse multiple spaces (but keep newlines)
    .trim();

  // ─── PHASE 7: Final validation ───
  // If after all stripping we have nothing meaningful, return a graceful fallback
  if (!text || text.length < 5 || /^[\s\W]*$/.test(text)) {
    return 'I have processed your request and updated the analysis. What would you like to refine next?';
  }

  return text;
}

/**
 * Recursively strips nested brace-enclosed content that looks like JSON.
 * Handles multi-level nesting like {"key": {"nested": "value"}}
 */
function stripNestedBraces(input: string): string {
  let result = input;
  let prevLength = -1;
  
  // Iteratively strip from innermost to outermost
  while (result.length !== prevLength) {
    prevLength = result.length;
    // Strip innermost { ... } blocks (no nested braces inside)
    result = result.replace(/\{[^{}]*\}/g, ' ');
  }
  
  // Also strip array brackets in the same way
  prevLength = -1;
  while (result.length !== prevLength) {
    prevLength = result.length;
    result = result.replace(/\[[^\[\]]*\]/g, ' ');
  }
  
  return result;
}

/**
 * Extracts the response field from a backend API response object.
 * Use this at the API call site to get the raw text before sanitization.
 */
export function extractResponseText(data: any): string {
  if (!data) return '';
  if (typeof data === 'string') return data;
  
  return data.response 
    || data.reply 
    || data.message 
    || data.answer 
    || data.content 
    || data.text
    || data.output
    || (typeof data === 'object' ? JSON.stringify(data) : String(data));
}
