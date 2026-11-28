// Create elements without interpreting data values as markup.
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'className') el.className = value;
    else if (key === 'onclick') el.addEventListener('click', value);
    else el.setAttribute(key, String(value));
  }
  el.append(...children.filter((child) => child !== null && child !== undefined));
  return el;
}
