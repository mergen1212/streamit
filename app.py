import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
from datetime import datetime

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---

def get_current_season():
    """Определяет текущий сезон по дате."""
    month = datetime.now().month
    if month in [12, 1, 2]:
        return "winter"
    elif month in [3, 4, 5]:
        return "spring"
    elif month in [6, 7, 8]:
        return "summer"
    return "autumn"

@st.cache_data
def process_data(df, city):
    """
    Фильтрует данные по городу, считает скользящее среднее 
    и определяет аномалии.
    """
    # Фильтрация по городу
    df_city = df[df['city'] == city].copy()
    df_city['timestamp'] = pd.to_datetime(df_city['timestamp'])
    df_city = df_city.sort_values('timestamp')
    
    # Скользящее среднее
    df_city['moving_avg'] = df_city['temperature'].rolling(window=30).mean()
    
    # Статистика по сезонам
    season_stats = df_city.groupby('season')['temperature'].agg(['mean', 'std']).reset_index()
    
    # Объединяем для расчета аномалий
    df_city = pd.merge(df_city, season_stats, on='season', how='left')
    
    # Границы нормальности (Mean +/- 2*STD)
    df_city['lower_bound'] = df_city['mean'] - 2 * df_city['std']
    df_city['upper_bound'] = df_city['mean'] + 2 * df_city['std']
    
    # Флаг аномалии
    df_city['is_anomaly'] = (df_city['temperature'] < df_city['lower_bound']) | \
                            (df_city['temperature'] > df_city['upper_bound'])
    
    return df_city, season_stats

def get_weather_from_api(city, api_key):
    """Запрос к OpenWeatherMap API."""
    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "q": city,
        "appid": api_key,
        "units": "metric"
    }
    response = requests.get(url, params=params)
    return response

# --- ИНТЕРФЕЙС STREAMLIT ---

st.title("🌤️ Погодный Аналитик")

# 1. Загрузка файла
st.sidebar.header("Настройки")
uploaded_file = st.sidebar.file_uploader("Загрузите файл с историческими данными (CSV)", type="csv")

if uploaded_file is not None:
    try:
        df = pd.read_csv(uploaded_file)
        
        # Проверка структуры файла
        required_cols = {'city', 'timestamp', 'temperature', 'season'}
        if not required_cols.issubset(df.columns):
            st.error(f"Файл должен содержать колонки: {', '.join(required_cols)}")
        else:
            # 2. Выбор города
            city_list = df['city'].unique()
            selected_city = st.sidebar.selectbox("Выберите город", city_list)
            
            # Обработка данных
            city_data, season_stats = process_data(df, selected_city)
            
            st.header(f"Анализ данных: {selected_city}")
            
            # 3. Описательная статистика
            st.subheader("📊 Описательная статистика")
            st.dataframe(city_data.describe()[['temperature']])
            
            # 4. Временной ряд с аномалиями
            st.subheader("📈 Временной ряд температур")
            
            fig = go.Figure()
            
            # Линия температуры
            fig.add_trace(go.Scatter(
                x=city_data['timestamp'], 
                y=city_data['temperature'],
                mode='lines',
                name='Температура',
                line=dict(color='blue', width=1)
            ))
            
            # Точки аномалий
            anomalies = city_data[city_data['is_anomaly']]
            fig.add_trace(go.Scatter(
                x=anomalies['timestamp'],
                y=anomalies['temperature'],
                mode='markers',
                name='Аномалии',
                marker=dict(color='red', size=6, symbol='x')
            ))
            
            # Линия скользящего среднего
            fig.add_trace(go.Scatter(
                x=city_data['timestamp'],
                y=city_data['moving_avg'],
                mode='lines',
                name='Скользящее среднее (30д)',
                line=dict(color='orange', width=2)
            ))
            
            st.plotly_chart(fig, use_container_width=True)
            
            # 5. Сезонные профили
            st.subheader("📅 Сезонные профили")
            # Отображаем таблицу со средним и std
            st.table(season_stats.set_index('season').rename(
                columns={'mean': 'Средняя темп.', 'std': 'Станд. отклонение'}
            ))
            
            # 6. Работа с API и текущей погодой
            st.divider()
            st.subheader("🌍 Текущая погода (Live)")
            
            api_key = st.sidebar.text_input("Введите OpenWeatherMap API Key", type="password")
            
            if not api_key:
                st.info("Введите API Key в боковой панели, чтобы увидеть текущую погоду.")
            else:
                response = get_weather_from_api(selected_city, api_key)
                
                if response.status_code == 200:
                    current_data = response.json()
                    current_temp = current_data['main']['temp']
                    current_season = get_current_season()
                    
                    st.metric(label=f"Текущая температура в {selected_city}", value=f"{current_temp} °C")
                    st.write(f"Текущий сезон: **{current_season}**")
                    
                    # Сравнение с историей
                    season_row = season_stats[season_stats['season'] == current_season]
                    
                    if not season_row.empty:
                        mean = season_row.iloc[0]['mean']
                        std = season_row.iloc[0]['std']
                        lower = mean - 2 * std
                        upper = mean + 2 * std
                        
                        if lower <= current_temp <= upper:
                            st.success(f"✅ Температура в пределах нормы для сезона (Норма: {lower:.1f}°C ... {upper:.1f}°C)")
                        else:
                            st.error(f"⚠️ АНОМАЛИЯ! Температура выходит за рамки исторической нормы (Норма: {lower:.1f}°C ... {upper:.1f}°C)")
                    else:
                        st.warning("Недостаточно исторических данных для этого сезона.")
                        
                elif response.status_code == 401:
                    st.error(f"Ошибка авторизации: {response.text}")
                else:
                    st.error(f"Ошибка при получении данных: {response.status_code} - {response.reason}")

    except Exception as e:
        st.error(f"Произошла ошибка при чтении файла: {e}")
else:
    st.info("Пожалуйста, загрузите CSV файл с историческими данными для начала работы.")
