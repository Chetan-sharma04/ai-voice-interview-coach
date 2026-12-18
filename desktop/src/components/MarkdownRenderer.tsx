import { Fragment } from 'react';
import { CodeBlock } from './CodeBlock';
import { MermaidDiagram } from './MermaidDiagram';

interface MarkdownRendererProps {
  markdown: string;
}

function renderInline(text: string) {
  // Handle **bold** and `inline code` cleanly
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((tok, idx) => {
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return <strong key={idx}>{tok.slice(2, -2)}</strong>;
    }
    if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) {
      return (
        <code key={idx} className="inline-code">
          {tok.slice(1, -1)}
        </code>
      );
    }
    return <Fragment key={idx}>{tok}</Fragment>;
  });
}

export function MarkdownRenderer({ markdown }: MarkdownRendererProps) {
  const blocks: Array<{ kind: 'text'; body: string } | { kind: 'code'; lang: string; code: string }> = [];
  const fenceRe = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = fenceRe.exec(markdown)) !== null) {
    if (match.index > lastIndex) {
      blocks.push({ kind: 'text', body: markdown.slice(lastIndex, match.index) });
    }
    blocks.push({
      kind: 'code',
      lang: (match[1] || 'text').trim().toLowerCase(),
      code: match[2].trim(),
    });
    lastIndex = fenceRe.lastIndex;
  }
  if (lastIndex < markdown.length) {
    blocks.push({ kind: 'text', body: markdown.slice(lastIndex) });
  }

  return (
    <div className="markdown-body">
      {blocks.map((blk, bIdx) => {
        if (blk.kind === 'code') {
          if (blk.lang === 'mermaid') {
            return <MermaidDiagram key={bIdx} chart={blk.code} />;
          }
          return <CodeBlock key={bIdx} code={blk.code} language={blk.lang} />;
        }

        const lines = blk.body.split('\n');
        const elements: JSX.Element[] = [];
        let listItems: string[] = [];

        const flushList = (keyPrefix: string) => {
          if (listItems.length === 0) return;
          elements.push(
            <ul key={`${keyPrefix}-ul`} className="md-list">
              {listItems.map((item, i) => (
                <li key={i}>{renderInline(item)}</li>
              ))}
            </ul>
          );
          listItems = [];
        };

        lines.forEach((rawLine, lIdx) => {
          const line = rawLine.trim();
          if (!line) {
            flushList(`${bIdx}-${lIdx}`);
            return;
          }
          if (line.startsWith('### ') || line.startsWith('## ') || line.startsWith('# ')) {
            flushList(`${bIdx}-${lIdx}`);
            const heading = line.replace(/^#{1,3}\s+/, '');
            elements.push(
              <h4 key={`${bIdx}-${lIdx}`} className="md-heading">
                {renderInline(heading)}
              </h4>
            );
            return;
          }
          if (line.startsWith('- ') || line.startsWith('* ') || /^\d+\.\s+/.test(line)) {
            listItems.push(line.replace(/^(?:[-*]|\d+\.)\s+/, ''));
            return;
          }
          flushList(`${bIdx}-${lIdx}`);
          elements.push(
            <p key={`${bIdx}-${lIdx}`} className="md-p">
              {renderInline(line)}
            </p>
          );
        });
        flushList(`${bIdx}-end`);

        return <Fragment key={bIdx}>{elements}</Fragment>;
      })}
    </div>
  );
}
