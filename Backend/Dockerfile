
FROM eclipse-temurin:21-jdk AS build

WORKDIR /app

COPY gradlew .
COPY gradle/ gradle/
COPY build.gradle settings.gradle ./

RUN chmod +x gradlew

RUN ./gradlew --no-daemon help

COPY src/ src/

RUN ./gradlew --no-daemon clean bootJar \
    && JAR_FILE=$(find build/libs -maxdepth 1 -type f -name "*.jar" ! -name "*-plain.jar" | head -n 1) \
    && test -n "$JAR_FILE" \
    && cp "$JAR_FILE" app.jar

RUN cat > HealthCheck.java <<'EOF'
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

public class HealthCheck {
    public static void main(String[] args) throws Exception {
        HttpClient client = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(3))
                .build();

        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:8080/health"))
                .timeout(Duration.ofSeconds(3))
                .GET()
                .build();

        HttpResponse<String> response = client.send(
                request, HttpResponse.BodyHandlers.ofString());

        if (response.statusCode() != 200 ||
                !response.body().contains("\"status\":\"UP\"")) {
            System.exit(1);
        }
    }
}
EOF

RUN javac HealthCheck.java


FROM eclipse-temurin:21-jre

WORKDIR /app

RUN useradd --system --uid 1001 --create-home appuser

COPY --from=build --chown=appuser:appuser /app/app.jar app.jar
COPY --from=build --chown=appuser:appuser /app/HealthCheck.class HealthCheck.class

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["java", "HealthCheck"]

ENTRYPOINT ["java", "-jar", "app.jar"]
