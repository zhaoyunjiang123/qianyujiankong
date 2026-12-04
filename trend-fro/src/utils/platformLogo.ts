/**
 * 平台 logo 解析
 *
 * 正常构建：返回 /logos/xxx.png 静态路径
 * 单文件版：构建期注入的资源表里查找 data URI（public 目录资源无法被
 * vite 打包器处理，必须由构建脚本转成 base64 塞进来）
 */
import { inlineAssets } from './inlineAssets'

const LOGO_MAP: Record<string, string> = {
  'baidu': 'baidu.png',
  'bili': 'bili.png',
  'bilibili': 'bili.png',
  'bilibili-hot-search': 'bili.png',
  'cls': 'cls.png',
  'cls-hot': 'cls.png',
  'dy': 'dy.png',
  'douyin': 'dy.png',
  'pengpai': 'pengpai.png',
  'thepaper': 'pengpai.png',
  'tieba': 'tieba.png',
  'toutiao': 'toutiao.png',
  'weibo': 'weibo.png',
  'xiaohongshu': 'xiaohongshu.png',
  'zhihu': 'zhihu.png'
}

/** 解析平台 logo 的可用地址（优先内联 data URI） */
export function getPlatformLogo(platformId: string): string {
  const filename = LOGO_MAP[platformId] || `${platformId}.png`
  const inline = inlineAssets[`/logos/${filename}`]
  return inline || `/logos/${filename}`
}

/** 主站 logo */
export function getAppLogo(): string {
  return inlineAssets['/logo.png'] || '/logo.png'
}
