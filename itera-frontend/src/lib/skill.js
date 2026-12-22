// "Learn Python" above a title. Nothing for a request that already says it ("learning Chinese").
export function learnLine(skill) {
  if (/^learn(ing)?\b/i.test(skill)) return null
  return `Learn ${skill.charAt(0).toUpperCase()}${skill.slice(1)}`
}
