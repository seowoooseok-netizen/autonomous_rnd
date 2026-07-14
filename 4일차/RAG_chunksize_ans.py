def search(query, index, top_k=3):
    q = tokenize(query)
    scored = []
    for item in index:
        score = len(q & tokenize(item['text']))
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{'score': s, **it} for s, it in scored[:top_k]]

def answer_with_rag(question, index, top_k=3):
    hits = search(question, index, top_k=top_k)
    if not hits:
        return {'question': question, 'answer': '관련 학칙 조항을 찾지 못했습니다.', 'sources': []}
    context = '\n\n'.join(f"[{h['chunk_id']}] {h['text']}" for h in hits)
    r = client.chat.completions.create(
        model='gpt-4o-mini', temperature=0.1,
        messages=[
            {'role': 'system', 'content': 'Use only provided context from university regulations. Answer in Korean.'},
            {'role': 'user', 'content': f'질문: {question}\n\n학칙 문맥:\n{context}\n\n문맥에 없으면 모른다고 답하고 chunk_id를 bullet로 적으세요.'},
        ],
    )
    return {
        'question': question,
        'answer': r.choices[0].message.content,
        'sources': [h['chunk_id'] for h in hits],
    }

for size in [150, 280, 450]:
  cs = split_text(rules_text, chunk_size=size)
  idx = [{'chunk_id': f'C{i}', 'text': t} for i, t in enumerate(cs, 1)]
  # 임시 search
  #q = tokenize('석사학위과정 수업연한')
  q = '석사학위과정 수업연한'
  rag = answer_with_rag(q, idx, top_k=3)
  
  print(f"Size : {size}")
  print(f"답변: {rag['answer']}")