package app.csnext.diagnostic

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject

// CS-next "Studio Dark" design system, adapted from the invideo mobile direction:
// near-black canvas, crisp white type, cream secondary text, and one sun-yellow
// accent for the primary creation action.

internal val CsVoid = Color(0xFF0B0B0C)
internal val CsSurface = Color(0xFF141416)
internal val CsCard = Color(0xFF1A1A1D)
internal val CsCardHigh = Color(0xFF232327)
internal val CsStroke = Color(0xFF2C2C32)
internal val CsStrokeSoft = Color(0xFF232328)
internal val CsInk = Color(0xFFFAFAF8)
internal val CsCream = Color(0xFFF3ECE1)
internal val CsMuted = Color(0xFF9C9CA5)
internal val CsDim = Color(0xFF6E6E77)
internal val CsAccent = Color(0xFFFEE32D)
internal val CsAccentInk = Color(0xFF0A0907)
internal val CsBlue = Color(0xFF6CBCFF)
internal val CsSuccess = Color(0xFF3DDC84)
internal val CsWarning = Color(0xFFFFB020)
internal val CsDanger = Color(0xFFFF6B6B)

// Legacy aliases kept so supporting sources that reference them stay coherent.
internal val Ink = CsInk
internal val Muted = CsMuted
internal val Accent = CsAccent

private val CsColorScheme = darkColorScheme(
    primary = CsAccent,
    onPrimary = CsAccentInk,
    secondary = CsBlue,
    onSecondary = CsAccentInk,
    background = CsVoid,
    onBackground = CsInk,
    surface = CsSurface,
    onSurface = CsInk,
    surfaceVariant = CsCard,
    onSurfaceVariant = CsMuted,
    outline = CsStroke,
    error = CsDanger,
    onError = CsInk,
)

@Composable
internal fun CsTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = CsColorScheme, content = content)
}

@Composable
internal fun CsBackground(content: @Composable () -> Unit) {
    Box(
        Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(Color(0xFF19191D), CsVoid, CsVoid)
                )
            )
    ) { content() }
}

@Composable
internal fun CsScreenHeader(
    title: String,
    subtitle: String = "",
    leading: (@Composable () -> Unit)? = null,
    trailing: (@Composable RowScope.() -> Unit)? = null,
) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        if (leading != null) {
            leading()
            Spacer(Modifier.width(10.dp))
        }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(title, color = CsInk, fontSize = 24.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp)
            if (subtitle.isNotBlank()) Text(subtitle, color = CsMuted, fontSize = 12.sp, lineHeight = 17.sp)
        }
        if (trailing != null) trailing()
    }
}

@Composable
internal fun CsSectionLabel(text: String) {
    Text(
        text.uppercase(),
        color = CsMuted,
        fontSize = 10.sp,
        letterSpacing = 1.4.sp,
        fontWeight = FontWeight.SemiBold,
    )
}

@Composable
internal fun CsCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    containerColor: Color = CsCard,
    borderColor: Color = CsStrokeSoft,
    contentPadding: Dp = 16.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val base = modifier
        .fillMaxWidth()
        .clip(RoundedCornerShape(18.dp))
        .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
    Surface(
        modifier = base,
        shape = RoundedCornerShape(18.dp),
        color = containerColor,
        border = BorderStroke(1.dp, borderColor),
    ) {
        Column(
            Modifier.padding(contentPadding),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            content = content,
        )
    }
}

@Composable
internal fun CsPrimaryButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier,
        shape = RoundedCornerShape(50),
        colors = ButtonDefaults.buttonColors(
            containerColor = CsAccent,
            contentColor = CsAccentInk,
            disabledContainerColor = Color(0xFF3A3A2A),
            disabledContentColor = Color(0xFF8A8A70),
        ),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 12.dp),
    ) {
        Text(text, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
    }
}

@Composable
internal fun CsGhostButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier,
        shape = RoundedCornerShape(50),
        border = BorderStroke(1.dp, if (enabled) CsStroke else CsStrokeSoft),
        colors = ButtonDefaults.outlinedButtonColors(
            contentColor = CsInk,
            disabledContentColor = CsDim,
        ),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
    ) {
        Text(text, fontWeight = FontWeight.Medium, fontSize = 13.sp)
    }
}

@Composable
internal fun CsTextAction(text: String, onClick: () -> Unit, enabled: Boolean = true) {
    TextButton(onClick = onClick, enabled = enabled) {
        Text(text, color = if (enabled) CsAccent else CsDim, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
internal fun CsPill(
    text: String,
    selected: Boolean = false,
    onClick: (() -> Unit)? = null,
) {
    val modifier = Modifier
        .clip(RoundedCornerShape(50))
        .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(50),
        color = if (selected) CsAccent else CsCardHigh,
        border = BorderStroke(1.dp, if (selected) CsAccent else CsStroke),
    ) {
        Text(
            text,
            modifier = Modifier.padding(horizontal = 13.dp, vertical = 7.dp),
            color = if (selected) CsAccentInk else CsInk,
            fontSize = 12.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
        )
    }
}

@Composable
internal fun CsBadge(text: String, color: Color = CsAccent, background: Color = color.copy(alpha = 0.14f)) {
    Surface(shape = RoundedCornerShape(50), color = background) {
        Text(
            text,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            color = color,
            fontSize = 10.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = 0.4.sp,
        )
    }
}

@Composable
internal fun CsField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    minLines: Int = 1,
    maxLines: Int = if (minLines > 1) 6 else 1,
    singleLine: Boolean = minLines == 1,
    capitalization: KeyboardCapitalization = KeyboardCapitalization.Sentences,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier.fillMaxWidth(),
        label = { Text(label, fontSize = 12.sp) },
        singleLine = singleLine,
        minLines = minLines,
        maxLines = maxLines,
        shape = RoundedCornerShape(14.dp),
        keyboardOptions = KeyboardOptions(capitalization = capitalization),
        colors = OutlinedTextFieldDefaults.colors(
            focusedTextColor = CsInk,
            unfocusedTextColor = CsInk,
            focusedBorderColor = CsAccent,
            unfocusedBorderColor = CsStroke,
            cursorColor = CsAccent,
            focusedLabelColor = CsAccent,
            unfocusedLabelColor = CsMuted,
            focusedContainerColor = Color.Transparent,
            unfocusedContainerColor = Color.Transparent,
        ),
    )
}

@Composable
internal fun CsEmptyState(title: String, body: String) {
    Column(Modifier.fillMaxWidth().padding(vertical = 20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(title, color = CsInk, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        Text(body, color = CsMuted, fontSize = 12.sp, lineHeight = 18.sp)
    }
}

@Composable
internal fun CsDialog(
    title: String,
    action: String,
    dismiss: () -> Unit,
    confirm: () -> Unit,
    secondary: (@Composable RowScope.() -> Unit)? = null,
    canConfirm: Boolean = true,
    fields: @Composable ColumnScope.() -> Unit,
) {
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title, color = CsInk, fontWeight = FontWeight.Bold, fontSize = 18.sp) },
        text = {
            Column(
                Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                content = fields,
            )
        },
        confirmButton = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                secondary?.invoke(this)
                CsPrimaryButton(text = action, onClick = confirm, enabled = canConfirm)
            }
        },
        dismissButton = { TextButton(onClick = dismiss) { Text("Batal", color = CsMuted) } },
        containerColor = CsCard,
        shape = RoundedCornerShape(22.dp),
    )
}

internal fun JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }

internal fun JSONArray?.strings(): List<String> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optString(it).takeIf { value -> value.isNotBlank() } }

internal fun withoutIndex(source: JSONArray?, index: Int): JSONArray {
    val result = JSONArray()
    if (source == null) return result
    for (i in 0 until source.length()) if (i != index) result.put(source.opt(i))
    return result
}

@Composable
internal fun CsDot(color: Color, size: Dp = 8.dp) {
    Box(Modifier.size(size).clip(CircleShape).background(color))
}
