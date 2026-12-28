// Loads our own copy of Mermaid when the theme draws the first diagram. The theme sets it up
// only once, but runs the scripts of a page on each visit. Loading Mermaid directly from the
// page would replace it with one that is not set up, and the next diagram gets wrong colors.
if (!window.mermaid) {
  let config, loading
  const load = () =>
    (loading ??= new Promise((resolve, reject) => {
      const script = document.createElement("script")
      script.src = "/assets/mermaid-12.4.1.min.js"
      script.onload = () => {
        window.mermaid.initialize(config) // the real one, which has replaced the one below
        resolve(window.mermaid)
      }
      script.onerror = () => {
        loading = undefined
        reject(new Error("Could not load Mermaid"))
      }
      document.head.append(script)
    }))
  window.mermaid = {
    initialize: (value) => { config = value },
    render: async (...args) => (await load()).render(...args),
  }
}
