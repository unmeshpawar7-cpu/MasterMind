// The support portal is plain HTML from the server at / and /help (no JavaScript). The app's old home routes
// (#/ and #/home, with ?section=) hand over to it, so earlier links keep working.
const SECTIONS = { services: "/#services", faq: "/help#faq", contact: "/help#contact" };

export function landingView(ctx) {
  window.location.replace(SECTIONS[ctx.query.get("section")] || "/");
}
