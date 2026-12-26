<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api.js'
import Worker from 'monaco-editor/esm/vs/editor/editor.worker?worker'
import 'monaco-editor/esm/vs/basic-languages/java/java.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/typescript/typescript.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/javascript/javascript.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/html/html.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/css/css.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/sql/sql.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/xml/xml.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/yaml/yaml.contribution.js'
import 'monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution.js'
import 'monaco-editor/esm/vs/editor/contrib/find/browser/findController.js'

const props = defineProps<{ text: string; path: string; light: boolean }>()
const emit = defineEmits<{ select: [text: string] }>()
const root = ref<HTMLElement>()
let view: monaco.editor.IStandaloneCodeEditor | undefined
const lang: Record<string,string> = { vue:'html', wxml:'xml', md:'markdown', js:'javascript', mjs:'javascript', cjs:'javascript', json:'javascript', ts:'typescript', py:'python', yml:'yaml' }
const theme = () => props.light ? 'vs' : 'vs-dark'
function render() {
  if (!view) return
  const extension = props.path.split('.').pop()?.toLowerCase() ?? ''
  const model = view.getModel()
  view.setModel(monaco.editor.createModel(props.text, lang[extension] || extension))
  model?.dispose()
  emit('select', '')
}
onMounted(() => {
  ;(self as any).MonacoEnvironment = { getWorker: () => new Worker() }
  view = monaco.editor.create(root.value!, {
    theme: theme(), readOnly:true, domReadOnly:true, model:null, minimap:{ enabled:false },
    automaticLayout:true, fontSize:13, lineHeight:22, fontFamily:'Consolas, monospace',
    scrollBeyondLastLine:false, wordWrap:'on', links:false, padding:{ top:12 }, renderLineHighlight:'none'
  })
  view.onDidChangeCursorSelection(({selection}) => emit('select', view?.getModel()?.getValueInRange(selection) || ''))
  render()
})
watch(() => [props.text, props.path], render)
watch(() => props.light, () => monaco.editor.setTheme(theme()))
onBeforeUnmount(() => {
  view?.getModel()?.dispose()
  view?.dispose()
})
</script>
<template><div ref="root" style="width:100%;height:480px;overflow:hidden"></div></template>
