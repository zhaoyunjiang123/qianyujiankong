import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'
import { readFileSync, writeFileSync, existsSync, readdirSync, statSync } from 'fs'
import { join, extname, relative } from 'path'
import { resizePng } from './scripts/optimize-images.mjs'

/** 是否为单文件构建（vite build --mode single） */
let isSingleMode = false

/** 单文件版内联图片的最大边长（像素）—— logo 原图 1536px 太大 */
const INLINE_MAX_SIZE = 192

/**
 * 把 public 目录下的图片转成 base64（内存处理，不改动原文件）。
 *
 * 过大图片会先在内存中缩放到 INLINE_MAX_SIZE，再转 data URI，
 * 避免单文件体积被个别大图撑爆。
 */
function collectPublicAssets(): Record<string, string> {
  const publicDir = resolve(__dirname, 'public')
  const entries: Record<string, string> = {}
  if (!existsSync(publicDir)) return entries

  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name)
      if (statSync(full).isDirectory()) {
        walk(full)
        continue
      }
      if (!/\.(png|jpe?g|gif|svg|webp|ico)$/i.test(name)) continue

      const mime = imageMime(name)
      let base64: string

      if (extname(name).toLowerCase() === '.png') {
        // PNG 走内存缩放，失败则回退原图
        try {
          const original = readFileSync(full)
          const resized = resizePng(original, INLINE_MAX_SIZE)
          base64 = (resized ? resized.buffer : original).toString('base64')
        } catch {
          base64 = readFileSync(full).toString('base64')
        }
      } else {
        base64 = readFileSync(full).toString('base64')
      }

      const key = '/' + relative(publicDir, full).split('\\').join('/')
      entries[key] = `data:${mime};base64,${base64}`
    }
  }

  walk(publicDir)
  return entries
}

/**
 * 单文件构建插件：把 JS / CSS / 图片全部内联进 index.html，
 * 产出可双击直接打开的单个 HTML 文件。
 *
 * 不引入第三方插件，避免与项目现有 vite 7 / @vitejs/plugin-vue 5.x 的
 * peer 依赖冲突。原理与 vite-plugin-singlefile 一致：
 *   1. 关掉资源哈希与代码分割，让产物只剩固定文件名
 *   2. 构建后把 JS/CSS 以内联 <script>/<style> 注入 HTML
 *   3. 图片转 base64 data URI
 */
function inlineEverything(options: { removeViteModuleLoader?: boolean } = {}) {
  const { removeViteModuleLoader = true } = options

  return {
    name: 'inline-everything',
    enforce: 'post' as const,
    apply: 'build' as const,
    configResolved(config: any) {
      // 仅单文件构建（mode=single）注入 public 资源表；
      // 普通构建走 /logos/xxx.png 静态路径
      isSingleMode = config.mode === 'single'
    },
    generateBundle(_options: unknown, bundle: Record<string, any>) {
      const htmlFile = Object.keys(bundle).find((f) => f.endsWith('.html'))
      if (!htmlFile) return

      const htmlAsset = bundle[htmlFile]
      let html: string = String(htmlAsset.source)

      // 待插入 </body> 前的脚本（普通脚本需等 DOM 就绪）
      const deferredScripts: string[] = []

      // 内联 JS 与 CSS，并把图片转成 data URI
      for (const fileName of Object.keys(bundle)) {
        const asset = bundle[fileName]
        if (fileName === htmlFile) continue

        if (fileName.endsWith('.js')) {
          // Vite 7 的 chunk 内容在 .code 上，静态资源在 .source 上
          const code = asset.code ?? asset.source
          if (code == null) continue
          // 关键 1：转义 </script>，否则 HTML 解析器会在 JS 字符串字面量里的
          // "</body>"、"</script>" 处提前闭合标签，把页面结构彻底打乱（白屏）。
          // html2canvas 里就有 '<body style="margin:0;">...</body>' 这种字符串。
          const safe = String(code)
            // 关键 1：转义可能提前闭合标签的序列。
            // </script 会让 HTML 解析器提前结束 script 元素；
            // </body、</html 虽在 script 内不解析，但部分老内核的解析器
            // 处理较弱，一并转义更稳妥（html2canvas 里有
            // '<body style="margin:0;">...</body>' 这种字符串）。
            .replace(/<\/(script|body|html)/gi, '<\\/$1')
          // 关键 2：用普通 <script> 而非 type="module"。
          // file:// 协议下部分浏览器内核（360 安全浏览器等）对 ES Module 支持有缺陷，
          // 会执行异常或迟迟不执行；产物已是单 chunk、无 import/export，
          // 转成普通脚本即可兼容所有内核。
          //
          // 普通脚本是同步执行的，若留在 <head> 里会在 #app 解析前就执行，
          // 拿不到挂载点 —— 所以先摘掉原 script 标签，末尾再插到 </body> 前。
          const scriptTag = `<script>\n${safe}\n</script>`
          html = html.replace(
            new RegExp(
              `\\s*<script\\b[^>]*\\bsrc="[^"]*${escapeRegExp(fileName)}"[^>]*>\\s*</script>`,
              'g'
            ),
            () => ''
          )
          deferredScripts.push(scriptTag)
          delete bundle[fileName]
        } else if (fileName.endsWith('.css')) {
          const css = asset.source ?? asset.code
          if (css == null) continue
          const tag = `<style>\n${String(css)}\n</style>`
          html = html.replace(
            new RegExp(
              `\\s*<link\\b[^>]*\\bhref="[^"]*${escapeRegExp(fileName)}"[^>]*>`,
              'g'
            ),
            () => `\n${tag}`
          )
          delete bundle[fileName]
        } else if (/\.(png|jpe?g|gif|svg|webp|ico)$/i.test(fileName)) {
          // 图片转 base64 内联
          const source = asset.source ?? asset.code
          if (source == null) continue
          const base64 =
            typeof source === 'string'
              ? Buffer.from(source, 'utf-8').toString('base64')
              : Buffer.from(source).toString('base64')
          const mime = imageMime(fileName)
          const dataUri = `data:${mime};base64,${base64}`

          // 替换所有对该文件的引用
          html = html.split(`/${fileName}`).join(dataUri)
          html = html.split(fileName).join(dataUri)
          delete bundle[fileName]
        }
      }

      // Vite 的 module preload polyfill 会以相对路径请求模块，
      // 单文件场景下无意义，直接移除
      if (removeViteModuleLoader) {
        html = html.replace(
          /<script type="module"[^>]*>\s*\/\* Vite 的 module preload polyfill \*\/[\s\S]*?<\/script>/g,
          ''
        )
      }

      // public 资源表（单文件模式下）。先收集一次，
      // 供下面两处使用：HTML 里的静态引用替换 + 运行时资源表注入
      const publicAssets = isSingleMode ? collectPublicAssets() : {}

      // 内联 HTML 里直接引用的 public 资源（如 favicon 的 /logo.png）
      if (Object.keys(publicAssets).length) {
        html = inlinePublicRefs(html, publicAssets)
      }

      // 注入 public 资源表，供运行时动态拼接的 /logos/xxx.png 使用。
      // 必须放在 inlinePublicRefs 之后 —— 否则资源表的键（文件路径）
      // 会被上面的替换逻辑误改成 data URI。
if (Object.keys(publicAssets).length) {
          const inject = `<script>window.__INLINE_ASSETS__=${JSON.stringify(publicAssets)};</script>`
          if (html.includes('</head>')) {
            html = html.replace('</head>', () => `${inject}\n</head>`)
          } else {
            html = inject + html
          }
        console.log(
          `[inline-everything] 已注入 ${Object.keys(publicAssets).length} 个 public 资源`
        )
      }

      // 把主脚本插到 </body> 前。
      // 普通 <script> 是同步执行的，必须等 DOM 解析到 #app 之后才能运行，
      // 否则 Vue 找不到挂载点，页面一片空白。
      if (deferredScripts.length) {
        const scripts = deferredScripts.join('\n')
        if (html.includes('</body>')) {
          html = html.replace('</body>', () => `${scripts}\n</body>`)
        } else {
          html += scripts
        }
      }

      htmlAsset.source = html
    }
  }
}

/**
 * 把 HTML 中引用的 public 目录静态资源（/logo.png 等）替换成 data URI。
 * public 资源被 vite 原样复制到产物目录、不进 bundle，
 * 单文件场景下必须内联，否则引用会指向不存在的相对路径。
 *
 * 复用 collectPublicAssets 的结果，保证 favicon 与资源表用的是同一份
 * （缩放后的）数据，不会出现两个不同版本。
 */
function inlinePublicRefs(html: string, assets: Record<string, string>): string {
  for (const [rel, dataUri] of Object.entries(assets)) {
    // 同时替换 "/logo.png" 与 "./logo.png" 两种写法
    // 用 split/join 而非 replace：base64 里可能含 $& 等序列
    html = html.split(`"${rel}"`).join(`"${dataUri}"`)
    html = html.split(`".${rel}"`).join(`"${dataUri}"`)
  }
  return html
}

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function imageMime(fileName: string): string {
  const ext = fileName.split('.').pop()!.toLowerCase()
  const map: Record<string, string> = {
    png: 'image/png',
    jpg: 'image/jpeg',
    jpeg: 'image/jpeg',
    gif: 'image/gif',
    svg: 'image/svg+xml',
    webp: 'image/webp',
    ico: 'image/x-icon'
  }
  return map[ext] || 'application/octet-stream'
}

/**
 * 单文件构建：npm run build:single
 * 产物输出到 dist-single/黔舆监控-单文件版.html
 */
function singleFileBuild() {
  return defineConfig({
    base: './',
    plugins: [vue(), inlineEverything()],
    resolve: {
      alias: { '@': resolve(__dirname, 'src') }
    },
    build: {
      outDir: 'dist-single',
      emptyOutDir: true,
      assetsInlineLimit: 100 * 1024 * 1024,
      cssCodeSplit: false,
      rollupOptions: {
        output: {
          inlineDynamicImports: true,
          entryFileNames: 'app.js',
          assetFileNames: 'app.[ext]',
          // 输出 IIFE 而非 ESM：
          // 单文件版要用普通 <script> 内联（file:// 下部分浏览器内核对
          // ES Module 支持有缺陷）。IIFE 没有顶层 import/export，
          // 才能当普通脚本执行。
          format: 'iife',
          name: 'TrendRadarApp',
          extend: true
        }
      }
    }
  })
}

export default defineConfig(({ mode }) => {
  // vite build --mode single -> 走单文件构建
  if (mode === 'single') {
    return singleFileBuild()
  }

  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': resolve(__dirname, 'src')
      }
    },
    server: {
      port: 3000,
      proxy: {
        // /api 同时承载 REST 与预警 WebSocket（/api/alerts/ws），
        // 必须开 ws 通道，否则握手超时会话、前端实时预警收不到任何推送
        '/api': {
          target: 'http://localhost:8000',
          changeOrigin: true,
          ws: true
        },
        // 主数据推送通道（/ws/updates），后端连接后不主动发消息，客户端需发 ping 保活
        '/ws': {
          target: 'http://localhost:8000',
          changeOrigin: true,
          ws: true
        }
      }
    }
  }
})
