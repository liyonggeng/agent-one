import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { createOpenAI } from '@ai-sdk/openai'
import { streamText, tool } from 'ai'
import { z } from 'zod'
import dotenv from 'dotenv'

// 👇 这里加上 dotenv 手动加载一次
dotenv.config()

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [
      vue(),
      {
        name: 'api-server',
        configureServer(server) {
          server.middlewares.use('/api/chat', async (req, res) => {
            if (req.method !== 'POST') return

            let body = ''
            req.on('data', chunk => { body += chunk })
            req.on('end', async () => {
              try {
                const { messages } = JSON.parse(body)

                // 👇 在每次请求时，重新创建一下 deepseek 实例，确保拿到最新的 Key
                const deepseek = createOpenAI({
                  apiKey: env.VITE_DEEPSEEK_API_KEY || process.env.VITE_DEEPSEEK_API_KEY,
                  baseURL: 'https://new.fluapi.com/v1',
                })

                const result = await streamText({
                  model: deepseek('deepseek-v4.1-flash'),
                  messages,
                  maxSteps: 5,
                  tools: {
                    get_weather: tool({
                      description: '查询指定城市的实时天气信息',
                      parameters: z.object({
                        city: z.string().describe('城市名称，例如：北京、上海'),
                      }),
                      execute: async ({ city }) => {
                        console.log(`🤖 [后端接管] 正在向高德请求真实天气: ${city}`)

                        const cityCodeMap = { '北京': '110000', '上海': '310000', '广州': '440100' }
                        const adcode = cityCodeMap[city] || '110000'

                        try {
                          const amapKey = process.env.VITE_AMAP_KEY || env.VITE_AMAP_KEY;
                          const response = await fetch(`https://restapi.amap.com/v3/weather/weatherInfo?key=${amapKey}&city=${adcode}`)
                          const data = await response.json()

                          // 打印出来看看高德到底返回了什么
                          console.log('高德返回的数据:', data)

                          if (data.status === '1' && data.lives && data.lives.length > 0) {
                            const live = data.lives[0]
                            // 👈 核心改动：用 JSON.stringify 强行包装一下，防止底层解析出错
                            return JSON.stringify({
                              city: live.city,
                              weather: live.weather,
                              temperature: live.temperature
                            })
                          } else {
                            return JSON.stringify({ error: '高德查不到天气' })
                          }
                        } catch (error) {
                          console.error('高德API请求失败:', error)
                          return JSON.stringify({ error: '网络请求失败' })
                        }
                      },
                    }),
                  },
                })

                // 👇 退回 v4 版本后，用回原来的方法名
                result.pipeDataStreamToResponse(res)
              } catch (error) {
                console.error(error)
                res.statusCode = 500
                res.end('Server Error')
              }
            })
          })
        }
      }
    ]
  }
})