/**
 * 内联资源表
 *
 * 正常构建：空对象 —— 走 /logos/xxx.png 静态路径。
 * 单文件构建（vite build --mode single）：构建插件在 HTML 里注入
 * window.__INLINE_ASSETS__（public 目录图片的 base64 data URI），
 * 运行时从这里读取，实现单文件离线可用。
 *
 * 用全局变量而非打包期常量：打包期的常量会被 rollup 判定为
 * "值恒为空" 而 tree-shake 掉，根本进不了产物。
 */
declare global {
  interface Window {
    __INLINE_ASSETS__?: Record<string, string>
  }
}

export const inlineAssets: Record<string, string> =
  (typeof window !== 'undefined' && window.__INLINE_ASSETS__) || {}
