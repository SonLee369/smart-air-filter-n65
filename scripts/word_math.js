// Convert the small LaTeX subset used in the thesis into editable Word equations (OMML).
const D = require("docx");

const symbols = {
  alpha: "α", beta: "β", gamma: "γ", eta: "η", lambda: "λ", sigma: "σ", Delta: "Δ",
  times: "×", cdot: "·", odot: "⊙", le: "≤", ge: "≥", approx: "≈", propto: "∝",
  prime: "′", lVert: "‖", rVert: "‖", lvert: "|", rvert: "|", quad: "\u2003", ",": "\u2009",
  log: "log", max: "max", min: "min", tanh: "tanh",
};

function mathRun(text, upright = false) {
  return new D.MathRun({ text, normalText: upright });
}

function accent(children) {
  const result = new D.XmlComponent("m:acc");
  const body = new D.XmlComponent("m:e");
  body.root.push(...children);
  result.root.push(body);
  return result;
}

function mathEquation(source) {
  const tokens = source.match(/\\[a-zA-Z]+|\\.|[A-Za-z]+|\d+(?:[.,]\d+)?|\s+|[^\s]/gu) || [];
  let pos = 0;
  const skip = () => { while (pos < tokens.length && /^\s+$/.test(tokens[pos])) pos++; };

  function group() {
    skip();
    if (tokens[pos++] !== "{") throw new Error(`Expected a math group in ${source}`);
    return sequence(true);
  }

  function literal() {
    skip();
    if (tokens[pos++] !== "{") throw new Error(`Expected text in ${source}`);
    const start = pos;
    while (pos < tokens.length && tokens[pos] !== "}") pos++;
    if (pos === tokens.length) throw new Error(`Unclosed math text in ${source}`);
    return tokens.slice(start, pos++).join("");
  }

  function sequence(inGroup = false) {
    const children = [];
    while (pos < tokens.length) {
      skip();
      if (pos === tokens.length) break;
      if (tokens[pos] === "}") {
        if (!inGroup) throw new Error(`Unexpected } in ${source}`);
        pos++;
        return children;
      }
      children.push(atom());
    }
    if (inGroup) throw new Error(`Unclosed math group in ${source}`);
    return children;
  }

  function atom() {
    const token = tokens[pos++];
    let base;
    switch (token) {
      case "\\frac": base = new D.MathFraction({ numerator: group(), denominator: group() }); break;
      case "\\sqrt": base = new D.MathRadical({ children: group() }); break;
      case "\\hat": base = accent(group()); break;
      case "\\mathrm":
      case "\\text": base = mathRun(literal(), true); break;
      case "\\paren": base = new D.MathRoundBrackets({ children: group() }); break;
      case "\\bracket": base = new D.MathSquareBrackets({ children: group() }); break;
      case "\\argmin": base = new D.MathLimitLower({ children: [mathRun("arg min", true)], limit: group() }); break;
      case "\\sum": {
        const subScript = group();
        base = new D.MathSum({ children: group(), subScript, limits: "side" });
        break;
      }
      default:
        if (token.startsWith("\\")) {
          const symbol = symbols[token.slice(1)];
          if (!symbol) throw new Error(`Unknown math command ${token} in ${source}`);
          base = mathRun(symbol, /^(log|max|min|tanh)$/.test(symbol));
        } else {
          if (/^[{}_^]$/.test(token)) throw new Error(`Unexpected ${token} in ${source}`);
          base = mathRun(token.replace(/-/g, "−"));
        }
    }
    let subScript, superScript;
    skip();
    while (tokens[pos] === "_" || tokens[pos] === "^") {
      const marker = tokens[pos++];
      const content = group();
      if (marker === "_") subScript = content;
      else superScript = content;
      skip();
    }
    const children = [base];
    if (subScript && superScript) return new D.MathSubSuperScript({ children, subScript, superScript });
    if (subScript) return new D.MathSubScript({ children, subScript });
    if (superScript) return new D.MathSuperScript({ children, superScript });
    return base;
  }

  return new D.Math({ children: sequence() });
}

module.exports = { mathEquation };
