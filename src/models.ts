export const DEEPSEEK_MODELS = [
  { id: 'deepseek-flash', name: 'DeepSeek-V4.1-Flash', note: '多模态 · 支持图片', vision: true },
  { id: 'deepseek-v4-pro', name: 'DeepSeek-V4-Pro', note: '深度推理 · 仅文本', vision: false },
]

export function modelInfo(id: string) {
  return DEEPSEEK_MODELS.find(m => m.id === id) || DEEPSEEK_MODELS[0]!
}