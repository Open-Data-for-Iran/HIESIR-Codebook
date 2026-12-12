// The browser selects spans. Only Python can confirm a saved decision.
function render({ model, el }) {
  const grid = document.createElement("div");
  grid.className = "parts-grid";
  el.replaceChildren(grid);
  function add(parent, tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }
  function fa(node) {
    node.dir = "rtl";
    node.lang = "fa";
    return node;
  }
  const buttons = new Map();
  const range = r => "[" + r.start + ", " + r.end + ")";
  const cards = model.get("cards");
  if (!cards.length) add(grid, "p", "Select one or more decisions above to see their parts.");
  for (const card of cards) {
    const root = add(grid, "div", null, "part-card");
    const header = add(root, "header");
    add(header, "strong", card.kind + " · #" + card.number);
    const state = add(header, "small");
    const examples = card.examples;
    if (card.rule) {
      const rule = card.rule;
      add(root, "p", rule.case + " · Level " + rule.level + " · " + examples.length + " annual matches");
      fa(add(root, "div", rule.heading, "context"));
      add(root, "p", rule.note || "Use the population named in this heading.");
      if (rule.members) add(root, "small", "Heading terms · " + rule.members.split("|").join(" / "));
    }
    const picker = add(root, "select");
    picker.setAttribute("aria-label", "Annual example");
    for (const rec of examples) {
      const opt = add(picker, "option", rec.year + " / " + rec.code + " · " + card.sources[rec.item].text +
        (rec.context ? " — " + rec.context.quote : ""));
      opt.dir = "ltr";
    }
    const detail = add(root, "div");
    function example() {
      detail.replaceChildren();
      const rec = examples[picker.selectedIndex];
      const modes = add(detail, "div", null, "modes");
      const source = add(detail, "div", null, "source");
      const choices = add(detail, "div", null, "choices");
      const groups = new Map([["Item parts", rec.parts]]);
      for (const [role,name] of [["combined","Combined"],["expanded","Expanded"],["referenced","Referenced group"],["possible_reference","Possible group"]]) {
        const parts = rec.compositions.filter(p => p.role === role);
        if (parts.length) groups.set(name, parts);
      }
      function display(name) {
        const parts = groups.get(name);
        Array.from(modes.children).forEach(b=>b.setAttribute("aria-pressed",String(b.textContent===name)));
        choices.replaceChildren();
        const counts = new Map();
        const key = r => r.source + range(r);
        for (const p of parts) for (const r of p.spans)
          counts.set(key(r), (counts.get(key(r)) || 0) + 1);
        function select(part) {
          source.replaceChildren();
          const qualifier = part.spans.find(r=>r.role==="qualifier");
          if (qualifier) add(source,"div","Qualifier · " + qualifier.quote + " " + range(qualifier),"source-meta");
          if (part.connector) add(source, "small", "Added connector · " + part.connector + " (no source span)");
          for (const id of new Set(part.spans.map(r => r.source))) {
            const src = card.sources[id], chars = Array.from(src.text);
            const refs = part.spans.filter(r => r.source === id);
            if (part.reference?.source===id) refs.push(part.reference);
            const meta = add(source, "div", null, "source-meta");
            add(meta, "span", id + " · p. " + src.page);
            add(meta, "code", refs.map(range).join(" + "));
            const line = fa(add(source, "div"));
            let pos = 0;
            for (const r of refs) {
              line.append(chars.slice(pos, r.start).join(""));
              const mark = add(line, "mark", chars.slice(r.start,r.end).join(""), r===part.reference ? "pointer" : r.role==="qualifier" ? "qualifier" : counts.get(key(r))>1 ? "shared" : "");
              mark.title = range(r);
              pos = r.end;
            }
            line.append(chars.slice(pos).join(""));
          }
          Array.from(choices.children).forEach((b,i) => b.setAttribute("aria-pressed",String(parts[i]===part)));
        }
        for (const part of parts) {
          const button = add(choices,"button");
          fa(add(button,"span",part.text));
          add(button,"small",part.role.replaceAll("_", " "));
          button.onclick = () => select(part);
        }
        select(parts[0]);
      }
      if (groups.size > 1) {
        for (const name of groups.keys()) add(modes,"button",name).onclick=()=>display(name);
        add(detail,"small","Alternative readings of one amount. Select a reading to see its source spans.");
      } else if (rec.context) {
        add(detail,"small","Heading cited for context only. No words added.");
      }
      if (rec.compositions[0]?.role === "possible_reference")
        add(detail,"p","Tentative reading. The preceding list and the heading disagree.","error");
      display([...groups.keys()][1] || "Item parts");
      if (!card.rule && rec.rule_note) add(detail, "p", rec.rule_note);
      if (card.kind === "Inferences") add(detail, "p", "Proposed inclusion only. The name appears in the later source.");
      if (rec.parts.some(p=>p.role==="exclusion"))
        fa(add(detail,"div",rec.parts.filter(p=>p.role==="exclusion").map(p=>p.text).join(" · "),"context"));
      for (const p of rec.parts.filter(p=>p.role==="unresolved"))
        add(detail,"small","Unresolved reference · " + p.text + " " + range(p.spans[0]));
      add(detail, "p", rec.note);
      const box = add(detail, "div", null, "annual");
      add(box, "small", rec.year + " / " + rec.code + " · printed");
      fa(add(box, "div", rec.printed || "—"));
      const path = fa(add(box, "div"));
      rec.headings.forEach((label,i) => {
        if (i) path.append(" / ");
        add(path, label === rec.context?.quote ? "mark" : "span", label, label === rec.context?.quote ? "shared" : "");
      });
      if (rec.context) add(box, "small", "Rule #" + rec.rule + " · " + rec.context.source + " " + range(rec.context));
      else add(box, "small", "No heading cited");
    }
    picker.onchange = example;
    example();
    const footer = add(root, "footer");
    const message = add(footer, "small", card.agent);
    message.setAttribute("role", "status");
    const act = add(footer, "button", null, "act");
    function update(checked, msg, error) {
      state.textContent = checked ? "Approved" : "To review";
      act.textContent = checked ? "Take back" : "Approve";
      act.disabled = false;
      message.textContent = msg;
      message.className = error ? "error" : "";
      act.onclick = () => {
        act.disabled = true;
        message.textContent = "Saving…";
        model.set("decision", {number: card.number, checked: !checked, at: Date.now()});
        model.save_changes();
      };
    }
    buttons.set(card.number, update);
    update(card.checked, card.agent, false);
  }
  function respond() {
    const r = model.get("response");
    buttons.get(r.number)?.(r.error ? !r.checked : r.checked, r.error || "Saved to CSV", !!r.error);
  }
  model.on("change:response", respond);
  return () => model.off("change:response", respond);
}
export default {render};
